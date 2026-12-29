// Copyright Epic Games, Inc. All Rights Reserved.

#include "AI/EQS/DECombatSense.h"
#include "../../Demo/DEDemoDirector.h"
#include "AI/EQS/DEStableMovement.h"
#include "Actors/DECapturePoint.h"
#include "Characters/DEAgent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "EnvironmentQuery/Items/EnvQueryItemType_VectorBase.h"
#include "GAS/Abilities/DEGA_Attack.h"
#include "Misc/CommandLine.h"

namespace DECombatSense
{

bool IsEnabled()
{
	static const bool bEnabled = []
	{
		int32 Value = DEDemo::IsEnabled() ? 1 : 0;
		FParse::Value(FCommandLine::Get(), TEXT("CombatSense="), Value);
		return Value != 0 && DEStableMovement::IsEnabled();
	}();
	return bEnabled;
}

bool HasClearShot(const UWorld* World, const FVector& From, const FVector& To)
{
	// Characters do not block the visibility channel.
	const FVector Eye(0, 0, EyeHeight);
	return !World->LineTraceTestByChannel(From + Eye, To + Eye, ECC_Visibility,
		FCollisionQueryParams(SCENE_QUERY_STAT(DECombatSense), false));
}

void GetKnownEnemies(const ADEAgent& Agent, TArray<FVector>& Out)
{
	Out.Reset();
	const UWorld* World = Agent.GetWorld();
	if (!World) return;

	// A team decides in one frame, so its members share one round of traces.
	struct FSeen { uint64 Frame = 0; TWeakObjectPtr<const UWorld> World; TArray<FVector> Places; };
	static TMap<TPair<int32, int32>, FSeen> Cache;
	const int32 Env = Agent.GetEnvID_Implementation(), Team = Agent.GetTeamID_Implementation();
	FSeen& Seen = Cache.FindOrAdd({ Env, Team });
	if (Seen.Frame != GFrameCounter || Seen.World != World)
	{
		Seen = { GFrameCounter, World, {} };
		TArray<const ADEAgent*> Mates, Enemies;
		for (TActorIterator<ADEAgent> It(World); It; ++It)
		{
			if (It->IsAlive() && It->GetEnvID_Implementation() == Env)
			{
				(It->GetTeamID_Implementation() == Team ? Mates : Enemies).Add(*It);
			}
		}
		for (const ADEAgent* Enemy : Enemies)
		{
			const FVector Place = Enemy->GetActorLocation();
			if (Mates.ContainsByPredicate([&](const ADEAgent* Mate)
			{
				return FVector::Dist(Mate->GetActorLocation(), Place) <= Mate->VisionRange && HasClearShot(World, Mate->GetActorLocation(), Place);
			}))
			{
				Seen.Places.Add(Place);
			}
		}
	}
	for (const FVector& Place : Seen.Places)
	{
		if (FVector::Dist(Agent.GetActorLocation(), Place) <= Agent.VisionRange) Out.Add(Place);
	}
}

float ScorePlace(float Distance, float Now, float WeaponRange, bool bClearShot)
{
	const auto Excess = [WeaponRange](float D) { return FMath::Max(D - WeaponRange * 0.9f, 0.f); };
	const float Reach = FMath::Clamp(0.5f + (Excess(Now) - Excess(Distance)) / 1000.f, 0.f, 1.f);
	return 0.5f * Reach + (bClearShot && Distance <= WeaponRange ? 0.5f : 0.f);
}

}

UDEEnvQueryTest_Engage::UDEEnvQueryTest_Engage(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	Cost = EEnvTestCost::High;
	ValidItemType = UEnvQueryItemType_VectorBase::StaticClass();
	TestPurpose = EEnvTestPurpose::Score;
	ScoringEquation = EEnvTestScoreEquation::Linear;
	ScoringFactor.DefaultValue = DECombatSense::EngageWeight;
	ClampMinType = ClampMaxType = EEnvQueryTestClamping::SpecifiedValue;
	ScoreClampMin.DefaultValue = 0.f;
	ScoreClampMax.DefaultValue = 1.f;
	SetWorkOnFloatValues(true);
}

void UDEEnvQueryTest_Engage::RunTest(FEnvQueryInstance& QueryInstance) const
{
	const ADEAgent* Agent = Cast<ADEAgent>(QueryInstance.Owner.Get());
	if (!Agent || !Agent->GetAttackAbility() || Agent->GetCommandedClass() == EDEClassType::Support) return;

	// Taking a point comes first: do not walk off it after an enemy.
	for (const ADECapturePoint* Point : Agent->AssignedCapturePoints)
	{
		if (Point && Point->GetTeamID_Implementation() != Agent->GetTeamID_Implementation()
			&& FVector::Dist2D(Point->GetActorLocation(), Agent->GetActorLocation()) < Point->CaptureRadius) return;
	}

	TArray<FVector> Enemies;
	DECombatSense::GetKnownEnemies(*Agent, Enemies);
	if (Enemies.IsEmpty()) return;

	const float Range = Agent->GetAttackAbility()->GetRange();
	float Now = UE_BIG_NUMBER;
	for (const FVector& Enemy : Enemies) Now = FMath::Min(Now, FVector::Dist(Agent->GetActorLocation(), Enemy));
	const double Height = Agent->GetActorLocation().Z - Agent->GetNavAgentLocation().Z;
	for (FEnvQueryInstance::ItemIterator It(this, QueryInstance); It; ++It)
	{
		const FVector Place = GetItemLocation(QueryInstance, It.GetIndex()) + FVector(0, 0, Height);
		float Nearest = UE_BIG_NUMBER;
		bool bClear = false;
		for (const FVector& Enemy : Enemies)
		{
			const float Distance = FVector::Dist(Place, Enemy);
			Nearest = FMath::Min(Nearest, Distance);
			bClear = bClear || (Distance <= Range && DECombatSense::HasClearShot(QueryInstance.World, Place, Enemy));
		}
		It.SetScore(TestPurpose, FilterType, DECombatSense::ScorePlace(Nearest, Now, Range, bClear), 0.f, 0.f);
	}
}

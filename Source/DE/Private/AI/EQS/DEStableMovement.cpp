// Copyright Epic Games, Inc. All Rights Reserved.

#include "AI/EQS/DEStableMovement.h"
#include "AI/EQS/DECombatSense.h"
#include "../../Demo/DEDemoDirector.h"
#include "AIController.h"
#include "Characters/DEAgent.h"
#include "EnvironmentQuery/EnvQuery.h"
#include "EnvironmentQuery/EnvQueryOption.h"
#include "EnvironmentQuery/Tests/EnvQueryTest_Pathfinding.h"
#include "EnvironmentQuery/Tests/EnvQueryTest_Trace.h"
#include "Misc/CommandLine.h"
#include "Navigation/PathFollowingComponent.h"

void UDEEnvQueryGenerator_KeepPlace::GenerateItems(FEnvQueryInstance& QueryInstance) const
{
	if (Inner) Inner->GenerateItems(QueryInstance);

	const ADEAgent* Agent = Cast<ADEAgent>(QueryInstance.Owner.Get());
	if (!Agent) return;
	TArray<FNavLocation> Points;
	Points.Emplace(Agent->GetActorLocation());
	const AAIController* Controller = Cast<AAIController>(Agent->GetController());
	if (Controller && Controller->GetMoveStatus() == EPathFollowingStatus::Moving)
	{
		Points.Emplace(Agent->GetLastEQSTargetLocation());
	}
	ProjectAndFilterNavPoints(Points, QueryInstance);
	StoreNavPoints(Points, QueryInstance);
}

namespace DEStableMovement
{

bool IsEnabled()
{
	static const bool bEnabled = []
	{
		int32 Value = DEDemo::IsEnabled() ? 1 : 0;
		FParse::Value(FCommandLine::Get(), TEXT("StableMovement="), Value);
		return Value != 0;
	}();
	return bEnabled;
}

static int32 FindPlace(const TArray<FVector>& Places, const FVector& Where)
{
	// The candidate rings start at 100 cm, so this cannot mistake a neighbour for the place itself.
	constexpr double Same = 40.0;
	int32 Found = INDEX_NONE;
	double Nearest = FMath::Square(Same);
	for (int32 i = 0; i < Places.Num(); ++i)
	{
		const double Distance = FVector::DistSquaredXY(Places[i], Where);
		if (Distance < Nearest)
		{
			Nearest = Distance;
			Found = i;
		}
	}
	return Found;
}

EDecision Choose(const TArray<FVector>& Places, const TArray<float>& Scores, const FVector& Here,
	const TOptional<FVector>& Destination, const TArray<FVector>& Recent, int32& OutPlace)
{
	OutPlace = INDEX_NONE;
	if (!ensure(Places.Num() > 0 && Places.Num() == Scores.Num())) return EDecision::Keep;

	int32 Best = 0;
	float Low = Scores[0];
	for (int32 i = 1; i < Scores.Num(); ++i)
	{
		if (Scores[i] > Scores[Best]) Best = i;
		Low = FMath::Min(Low, Scores[i]);
	}
	const float Slack = Margin * (Scores[Best] - Low);

	// A place the query filtered out (too close to an ally or an enemy) is not in the list and is left.
	if (Destination.IsSet())
	{
		const int32 Current = FindPlace(Places, Destination.GetValue());
		if (Current != INDEX_NONE && Scores[Current] >= Scores[Best] - Slack) return EDecision::Keep;
	}
	const int32 Own = FindPlace(Places, Here);
	if (Best == Own) return EDecision::Hold;

	// A 1 m step ends before the next decision, and the agent stops. Take a longer one if it is about as good.
	constexpr double ShortStep = 200.0;
	const float OwnScore = Own != INDEX_NONE ? Scores[Own] : -1.f;
	int32 Pick = Best;
	if (FVector::DistXY(Places[Best], Here) < ShortStep)
	{
		for (int32 i = 0; i < Places.Num(); ++i)
		{
			if (FVector::DistXY(Places[i], Here) < ShortStep || Scores[i] < Scores[Best] - Slack || Scores[i] <= OwnScore) continue;
			if (Pick == Best || Scores[i] > Scores[Pick]) Pick = i;
		}
	}

	constexpr double SamePlace = 80.0;
	const bool bBack = Recent.ContainsByPredicate([&](const FVector& Was) { return FVector::DistXY(Was, Places[Pick]) < SamePlace; });
	if (bBack && Own != INDEX_NONE && Scores[Pick] <= OwnScore + Slack) return EDecision::Hold;

	OutPlace = Pick;
	return EDecision::Go;
}

UEnvQuery* MakeQuery(UEnvQuery* Source)
{
	if (!Source) return nullptr;
	// Shared by every agent: the EQS manager caches one instance per query object.
	static TMap<TWeakObjectPtr<UEnvQuery>, TWeakObjectPtr<UEnvQuery>> Made;
	if (UEnvQuery* Existing = Made.FindRef(Source).Get()) return Existing;

	UEnvQuery* Query = DuplicateObject<UEnvQuery>(Source, GetTransientPackage(),
		MakeUniqueObjectName(GetTransientPackage(), UEnvQuery::StaticClass(), TEXT("StableTacticalPositioning")));
	for (UEnvQueryOption* Option : Query->GetOptions())
	{
		if (!Option || !Option->Generator) continue;
		UDEEnvQueryGenerator_KeepPlace* Generator = NewObject<UDEEnvQueryGenerator_KeepPlace>(Option);
		Generator->Inner = Option->Generator;
		if (const UEnvQueryGenerator_ProjectedPoints* Points = Cast<UEnvQueryGenerator_ProjectedPoints>(Option->Generator)) Generator->ProjectionData = Points->ProjectionData;
		Generator->UpdateNodeVersion();
		Option->Generator = Generator;
		for (UEnvQueryTest* Test : Option->Tests)
		{
			// The asset only marks unreachable places down, which stretches the score range Margin refers to.
			if (UEnvQueryTest_Pathfinding* Path = Cast<UEnvQueryTest_Pathfinding>(Test)) Path->TestPurpose = EEnvTestPurpose::FilterAndScore;
			// EnemyVisibility: the asset looks from the floor, where almost everything is hidden.
			if (UEnvQueryTest_Trace* Trace = Cast<UEnvQueryTest_Trace>(Test); Trace && DECombatSense::IsEnabled())
			{
				constexpr float ItemToCentre = 80.f; // candidates lie 10 cm above the floor, actor centres 90 cm
				Trace->ItemHeightOffset.DefaultValue = ItemToCentre + DECombatSense::EyeHeight;
				Trace->ContextHeightOffset.DefaultValue = DECombatSense::EyeHeight;
			}
		}
		if (DECombatSense::IsEnabled())
		{
			UDEEnvQueryTest_Engage* Engage = NewObject<UDEEnvQueryTest_Engage>(Option);
			Engage->UpdateNodeVersion();
			Option->Tests.Add(Engage);
		}
	}
	Made.Add(Source, Query);
	return Query;
}

}

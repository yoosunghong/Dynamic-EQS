// Copyright Epic Games, Inc. All Rights Reserved.

#include "DEDemoSound.h"
#include "DEDemoDirector.h"
#include "DEGridView.h"
#include "../Player/DECompareView.h"
#include "Actors/DECapturePoint.h"
#include "Animation/DESupportAnimInstance.h"
#include "AudioDevice.h"
#include "Characters/DEAgent.h"
#include "Combat/DEProjectileBase.h"
#include "Components/AudioComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/ConfigCacheIni.h"
#include "Player/DESpectatorController.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundConcurrency.h"
#include "Sound/SoundCue.h"
#include "Sound/SoundWave.h"
#include "Team/DEMatchManager.h"
#include "UObject/ConstructorHelpers.h"

namespace
{
	const TCHAR* const DEDemoSoundNames[] = {
		TEXT("UI_Hover"), TEXT("UI_Click"), TEXT("UI_On"), TEXT("UI_Off"), TEXT("UI_Open"), TEXT("UI_Back"), TEXT("UI_Tick"), TEXT("UI_Select"),
		TEXT("Match_Start"), TEXT("Match_Win"), TEXT("Match_Lose"), TEXT("Match_Draw"),
		TEXT("Point_Blue"), TEXT("Point_Red"), TEXT("Point_Contest"),
		TEXT("Fire_Strike_1"), TEXT("Fire_Strike_2"), TEXT("Fire_Vanguard_1"), TEXT("Fire_Vanguard_2"), TEXT("Hit_Body"), TEXT("Hit_World"),
		TEXT("Agent_Down"), TEXT("Agent_Spawn"), TEXT("Heal"), TEXT("Step_1"), TEXT("Step_2"), TEXT("Step_3"), TEXT("Ambience") };
	static_assert(UE_ARRAY_COUNT(DEDemoSoundNames) == static_cast<int32>(EDESound::Num));

	constexpr int32 NumCourts = ADEDemoDirector::NumPairs * 2;
	constexpr int32 BlueTeam = 1;
	/** One step of the run cycle, cm. */
	constexpr float StrideLength = 190.f;
	const TCHAR* const ConfigSection = TEXT("DEDemo");

	USoundAttenuation* MakeAttenuation(UObject* Outer, float Full, float Falloff)
	{
		USoundAttenuation* Out = NewObject<USoundAttenuation>(Outer);
		Out->Attenuation.bAttenuate = true;
		Out->Attenuation.bSpatialize = true;
		Out->Attenuation.DistanceAlgorithm = EAttenuationDistanceModel::NaturalSound;
		Out->Attenuation.dBAttenuationAtMax = -40.f;
		Out->Attenuation.AttenuationShape = EAttenuationShape::Sphere;
		Out->Attenuation.AttenuationShapeExtents = FVector(Full, 0, 0);
		Out->Attenuation.FalloffDistance = Falloff;
		return Out;
	}

	USoundConcurrency* MakeLimit(UObject* Outer, int32 Count)
	{
		USoundConcurrency* Out = NewObject<USoundConcurrency>(Outer);
		Out->Concurrency.MaxCount = Count;
		Out->Concurrency.ResolutionRule = EMaxConcurrentResolutionRule::StopFarthestThenOldest;
		return Out;
	}
}

const TCHAR* UDEDemoSound::NameOf(EDESound Sound)
{
	return DEDemoSoundNames[static_cast<int32>(Sound)];
}

UDEDemoSound::UDEDemoSound()
{
	for (const TCHAR* Name : DEDemoSoundNames)
	{
		// Found from the class defaults, so that the package includes them.
		ConstructorHelpers::FObjectFinder<USoundWave> Wave(*FString::Printf(TEXT("/Game/Game/Sounds/Demo/SW_%s"), Name));
		Waves.Add(Wave.Object);
	}
	Counts.SetNumZeroed(static_cast<int32>(EDESound::Num));
}

void UDEDemoSound::Open(ADEDemoDirector* InDirector)
{
	Director = InDirector;
	Courts.SetNum(NumCourts);
	Near = MakeAttenuation(this, 250.f, 2200.f);
	Combat = MakeAttenuation(this, 1200.f, 6000.f);
	Major = MakeAttenuation(this, 4000.f, 9000.f);
	CombatLimit = MakeLimit(this, 14);
	StepLimit = MakeLimit(this, 6);
	GConfig->GetBool(ConfigSection, TEXT("SoundOn"), bOn, GGameUserSettingsIni);
	ApplyVolume();

	SpawnHandle = GetWorld()->AddOnActorSpawnedHandler(FOnActorSpawned::FDelegate::CreateUObject(this, &UDEDemoSound::OnSpawned));
	Ambience = UGameplayStatics::CreateSound2D(InDirector, GetWave(EDESound::Ambience), 1.f, 1.f, 0.f, nullptr, false, false);
	if (Ambience)
	{
		// Goes on while the match is paused.
		Ambience->bIsUISound = true;
		Ambience->Play();
		++Counts[static_cast<int32>(EDESound::Ambience)];
	}
}

void UDEDemoSound::Close()
{
	if (UWorld* World = GetWorld()) World->RemoveOnActorSpawnedHandler(SpawnHandle);
	if (Ambience) Ambience->Stop();
	Ambience = nullptr;
}

void UDEDemoSound::ApplyVolume() const
{
	if (FAudioDeviceHandle Device = GetWorld()->GetAudioDevice()) Device->SetTransientPrimaryVolume(bOn ? 1.f : 0.f);
}

void UDEDemoSound::Toggle()
{
	bOn = !bOn;
	GConfig->SetBool(ConfigSection, TEXT("SoundOn"), bOn, GGameUserSettingsIni);
	GConfig->Flush(false, GGameUserSettingsIni);
	ApplyVolume();
	if (bOn) Play(EDESound::On);
}

void UDEDemoSound::Play(EDESound Sound)
{
	if (Sound == EDESound::Tick)
	{
		// A fast drag passes many values within a few frames.
		const double Now = FPlatformTime::Seconds();
		if (Now - LastTick < 0.04) return;
		LastTick = Now;
	}
	++Counts[static_cast<int32>(Sound)];
	UGameplayStatics::PlaySound2D(Director.Get(), GetWave(Sound));
}

// ---------------------------------------------------------------------------
// Matches
// ---------------------------------------------------------------------------

bool UDEDemoSound::Place(const ADEMatchManager* Court, const FVector& World, bool bMajor, FVector& Out) const
{
	const ADESpectatorController* Controller = Director.IsValid() ? Cast<ADESpectatorController>(GetWorld()->GetFirstPlayerController()) : nullptr;
	if (!Court || !Controller) return false;
	switch (Director->GetMode())
	{
	case EDEDemoMode::Watch:
		Out = World;
		return Court == Watched.Get();

	case EDEDemoMode::Compare:
		for (int32 Side = 0; Side < 2 && Controller->IsComparing(); ++Side)
		{
			const FDECompareSide& S = Controller->GetCompareView()->GetSide(Side);
			if (S.Court.Get() != Court || !S.bFocused) continue;
			// As far away as it is from the middle of that picture, on that picture's side.
			const FVector Towards = (EarFront + EarRight * (Side ? 1.2 : -1.2)).GetSafeNormal();
			Out = Ear + Towards * (600.0 + FVector::Dist(World, S.Focus));
			return true;
		}
		return false;

	case EDEDemoMode::Grid:
	{
		if (!bMajor) return false;
		const TArray<FDEGridCell>& Cells = Director->GetGrid()->GetCells();
		const int32 Cell = Cells.IndexOfByPredicate([Court](const FDEGridCell& C) { return C.Court.Get() == Court; });
		if (Cell == INDEX_NONE) return false;
		const double Across = (Cell % ADEDemoDirector::NumPairs) / (ADEDemoDirector::NumPairs - 1.0) * 2.0 - 1.0;
		Out = Ear + (EarFront + EarRight * Across * 1.2).GetSafeNormal() * 1000.0;
		return true;
	}
	default:
		return false;
	}
}

void UDEDemoSound::PlayAt(EDESound Sound, int32 Variants, const ADEMatchManager* Court, const FVector& World, float Volume, bool bMajor)
{
	FVector At;
	if (!Place(Court, World, bMajor, At)) return;
	const int32 Index = static_cast<int32>(Sound) + FMath::RandHelper(Variants);
	++Counts[Index];
	const bool bStep = Sound == EDESound::Step;
	// Eight results can come close together on the overview.
	if (bMajor && Director->GetMode() == EDEDemoMode::Grid) Volume *= 0.5f;
	UGameplayStatics::PlaySoundAtLocation(Director.Get(), Waves[Index], At, Volume, bMajor ? 1.f : FMath::FRandRange(0.94f, 1.06f), 0.f,
		bMajor ? Major : bStep ? Near : Combat, bMajor ? nullptr : bStep ? StepLimit : CombatLimit);
}

void UDEDemoSound::MatchStarted(int32 Pair)
{
	bool bHeard = false;
	for (int32 Env = Pair * 2; Env < Pair * 2 + 2; ++Env)
	{
		Courts[Env].bKnown = false;
		FVector At;
		bHeard |= Place(Director->GetCourt(Env), FVector::ZeroVector, true, At);
	}
	// Both courts start together, and so do all pairs after a restart on the overview.
	const double Now = FPlatformTime::Seconds();
	if (!bHeard || Now - LastStart < 0.5) return;
	LastStart = Now;
	Play(EDESound::MatchStart);
}

void UDEDemoSound::Update()
{
	const ADESpectatorController* Controller = Cast<ADESpectatorController>(GetWorld()->GetFirstPlayerController());
	if (!Director.IsValid() || !Controller) return;
	const EDEDemoMode Mode = Director->GetMode();
	Controller->GetAudioListenerPosition(Ear, EarFront, EarRight);
	Watched = Mode == EDEDemoMode::Watch ? Controller->GetCourt() : nullptr;
	const bool bMatch = Mode == EDEDemoMode::Watch || Mode == EDEDemoMode::Compare || Mode == EDEDemoMode::Grid;
	if (Ambience) Ambience->SetVolumeMultiplier(bMatch ? 1.f : 0.6f);

	for (int32 Env = 0; Env < NumCourts; ++Env)
	{
		if (const ADEMatchManager* Court = Director->GetCourt(Env)) UpdateCourt(Court, Courts[Env]);
	}
}

void UDEDemoSound::UpdateCourt(const ADEMatchManager* Court, FCourtState& State)
{
	const double Now = GetWorld()->GetTimeSeconds();
	const TArray<ADEAgent*>& Agents = Court->GetAllAgents();
	const TArray<ADECapturePoint*>& Points = Court->GetCapturePoints();
	const bool bKnown = State.bKnown && State.Agents.Num() == Agents.Num() && State.Points.Num() == Points.Num();
	State.bKnown = true;
	State.Agents.SetNum(Agents.Num());
	State.Points.SetNum(Points.Num());

	const bool bEnded = Court->HasMatchEnded();
	if (bKnown && bEnded && !State.bEnded)
	{
		const int32 Winner = Court->GetFinalWinnerTeamID();
		// At the ear for the free camera; the other screens place it themselves.
		const FVector At = Director->GetMode() == EDEDemoMode::Watch ? Ear + EarFront * 200.0 : DECourts::CenterOf(Court);
		PlayAt(Winner == BlueTeam ? EDESound::MatchWin : Winner == 0 ? EDESound::MatchLose : EDESound::MatchDraw, 1, Court, At, 1.f, true);
	}
	State.bEnded = bEnded;

	for (int32 i = 0; i < Points.Num(); ++i)
	{
		const ADECapturePoint* Point = Points[i];
		if (!IsValid(Point)) continue;
		FPointState& S = State.Points[i];
		const int32 Owner = Point->GetOwnership();
		const bool bContested = Point->IsContested();
		if (bKnown && !bEnded)
		{
			if (Owner != S.Owner && Owner >= 0)
			{
				PlayAt(Owner == BlueTeam ? EDESound::PointBlue : EDESound::PointRed, 1, Court, Point->GetActorLocation(), 0.9f, true);
			}
			if (bContested && !S.bContested && Now >= S.NextAlarm)
			{
				// Agents at the edge step in and out.
				S.NextAlarm = Now + 6.0;
				PlayAt(EDESound::PointContest, 1, Court, Point->GetActorLocation(), 0.7f);
			}
		}
		S.Owner = Owner;
		S.bContested = bContested;
	}

	for (int32 i = 0; i < Agents.Num(); ++i)
	{
		const ADEAgent* Agent = Agents[i];
		if (!IsValid(Agent)) continue;
		FAgentState& S = State.Agents[i];
		const FVector At = Agent->GetActorLocation();
		const bool bAlive = Agent->IsAlive();
		if (bKnown && bAlive != S.bAlive)
		{
			PlayAt(bAlive ? EDESound::Spawn : EDESound::Down, 1, Court, At, 0.8f);
		}
		if (bAlive)
		{
			const USkeletalMeshComponent* Mesh = Agent->GetMesh();
			const UDESupportAnimInstance* Anim = Mesh ? Cast<UDESupportAnimInstance>(Mesh->GetAnimInstance()) : nullptr;
			if (Anim && Anim->bIsHealChanneling && Now >= S.NextHeal)
			{
				// The clip fades in and out, so repeats overlap into one hum.
				S.NextHeal = Now + 1.1;
				PlayAt(EDESound::Heal, 1, Court, At, 0.7f);
			}
			const float Moved = FVector::Dist2D(At, S.Place);
			S.Stride = !bKnown || Moved > 300.f ? 0.f : S.Stride + Moved;
			if (S.Stride >= StrideLength)
			{
				S.Stride = 0.f;
				if (Court == Watched.Get() && FVector::DistSquared(At, Ear) < FMath::Square(2400.0))
				{
					PlayAt(EDESound::Step, 3, Court, At, 0.6f);
				}
			}
		}
		S.Place = At;
		S.bAlive = bAlive;
	}
}

void UDEDemoSound::OnSpawned(AActor* Actor)
{
	ADEProjectileBase* Shot = Cast<ADEProjectileBase>(Actor);
	if (!Shot) return;
	// The blueprint's own impact cue would come from every court at once. HitBody and HitWorld replace it.
	if (USoundCue* Cue = Cast<USoundCue>(Shot->ImpactSound)) Cue->VolumeMultiplier = 0.f;

	const ADEAgent* Shooter = Cast<ADEAgent>(Shot->GetOwner());
	if (!Shooter) return;
	const bool bStrike = Shooter->GetCommandedClass() == EDEClassType::Strike;
	PlayAt(bStrike ? EDESound::FireStrike : EDESound::FireVanguard, 2, Shooter->GetMatchManager(), Shot->GetActorLocation(), bStrike ? 0.6f : 0.7f);
	Shot->OnProjectileHit_Delegate.AddDynamic(this, &UDEDemoSound::OnHit);
}

void UDEDemoSound::OnHit(const FDEProjectileHitData& Hit)
{
	// Courts stand far apart: the nearest one is the one that was hit.
	const ADEMatchManager* Nearest = nullptr;
	double Best = UE_BIG_NUMBER;
	for (int32 Env = 0; Env < NumCourts; ++Env)
	{
		const ADEMatchManager* Court = Director.IsValid() ? Director->GetCourt(Env) : nullptr;
		const double Distance = Court ? FVector::DistSquared2D(DECourts::CenterOf(Court), Hit.HitLocation) : UE_BIG_NUMBER;
		if (Distance < Best)
		{
			Best = Distance;
			Nearest = Court;
		}
	}
	PlayAt(Hit.bValidHit ? EDESound::HitBody : EDESound::HitWorld, 1, Nearest, Hit.HitLocation, Hit.bValidHit ? 0.7f : 0.45f);
}

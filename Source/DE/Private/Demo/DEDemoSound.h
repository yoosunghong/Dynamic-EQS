// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"
#include "DEDemoSound.generated.h"

class AActor;
class ADEAgent;
class ADEDemoDirector;
class ADEMatchManager;
class UAudioComponent;
class USoundAttenuation;
class USoundConcurrency;
class USoundWave;
struct FDEProjectileHitData;

/** One entry per wave in /Game/Game/Sounds/Demo, in the order of DEDemoSoundNames. */
enum class EDESound : uint8
{
	Hover, Click, On, Off, Open, Back, Tick, Select,
	MatchStart, MatchWin, MatchLose, MatchDraw,
	PointBlue, PointRed, PointContest,
	FireStrike, FireStrike2, FireVanguard, FireVanguard2, HitBody, HitWorld,
	Down, Spawn, Heal, Step, Step2, Step3, Ambience,
	Num
};

/**
 * Every sound of the demo. Interface sounds are asked for; match sounds come from watching the
 * courts, so the classes shared with training and evaluation do not know about them.
 *
 * Only what is on screen is heard. The free camera hears its court in place. In the comparison the
 * left court comes from the left and the right one from the right. The overview has eight courts,
 * so it keeps only match starts, results and captures.
 */
UCLASS(Transient)
class UDEDemoSound : public UObject
{
	GENERATED_BODY()

public:
	UDEDemoSound();

	void Open(ADEDemoDirector* InDirector);
	void Close();
	/** After the courts have been stepped. */
	void Update();
	/** Both courts of the pair were just reset. */
	void MatchStarted(int32 Pair);

	void Play(EDESound Sound);

	bool IsOn() const { return bOn; }
	void Toggle();

	USoundWave* GetWave(EDESound Sound) const { return Waves[static_cast<int32>(Sound)]; }
	static const TCHAR* NameOf(EDESound Sound);
	/** Times each sound was played, for the check run. */
	int32 GetCount(EDESound Sound) const { return Counts[static_cast<int32>(Sound)]; }

private:
	struct FAgentState
	{
		FVector Place = FVector::ZeroVector;
		float Stride = 0.f;
		double NextHeal = 0.0;
		bool bAlive = false;
	};
	struct FPointState
	{
		int32 Owner = -1;
		bool bContested = false;
		double NextAlarm = 0.0;
	};
	struct FCourtState
	{
		TArray<FAgentState> Agents;
		TArray<FPointState> Points;
		bool bEnded = false;
		/** False after a reset: take the state over without a sound. */
		bool bKnown = false;
	};

	/** Where the visitor hears something that happens at World on this court. False: not at all. */
	bool Place(const ADEMatchManager* Court, const FVector& World, bool bMajor, FVector& Out) const;
	/** Variants: that many entries from Sound on, one picked at random. */
	void PlayAt(EDESound Sound, int32 Variants, const ADEMatchManager* Court, const FVector& World, float Volume, bool bMajor = false);
	void UpdateCourt(const ADEMatchManager* Court, FCourtState& State);
	void ApplyVolume() const;

	void OnSpawned(AActor* Actor);
	UFUNCTION()
	void OnHit(const FDEProjectileHitData& Hit);

	UPROPERTY()
	TArray<TObjectPtr<USoundWave>> Waves;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> Near;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> Combat;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> Major;
	UPROPERTY()
	TObjectPtr<USoundConcurrency> CombatLimit;
	UPROPERTY()
	TObjectPtr<USoundConcurrency> StepLimit;
	UPROPERTY()
	TObjectPtr<UAudioComponent> Ambience;

	TWeakObjectPtr<ADEDemoDirector> Director;
	TArray<FCourtState> Courts;
	TArray<int32> Counts;
	FDelegateHandle SpawnHandle;
	/** Refreshed every frame. */
	TWeakObjectPtr<const ADEMatchManager> Watched;
	FVector Ear = FVector::ZeroVector;
	FVector EarFront = FVector::ForwardVector;
	FVector EarRight = FVector::RightVector;
	double LastStart = -10.0;
	double LastTick = -10.0;
	bool bOn = true;
};

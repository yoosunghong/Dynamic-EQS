// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "DEDemoPolicy.h"
#include "GameFramework/Actor.h"
#include "StructUtils/InstancedStruct.h"
#include "DEDemoDirector.generated.h"

class ADEAgent;
class ADEMatchManager;
class ADEScholaEnvironment;
class ADESpectatorController;
class SDEDemoScreen;
class UDEDemoSound;
class UDEGridView;
class UNNEModelData;

namespace DEDemo
{
	/** True in the DEDemo target, or with -DEDemo on the command line. Off for training and evaluation. */
	bool IsEnabled();
	const TCHAR* const Map = TEXT("/Game/Game/Maps/Training/Skyreach_5v5");
}

enum class EDESound : uint8;
enum class EDEDemoMode : uint8 { Menu, Compare, Grid, Watch, Results, Help };

/** The fixed weights on the hand-set side. */
enum class EDEFixedWeights : uint8
{
	HandSet,	// arm H of the experiment (design.json)
	Mean,		// arm M: per-role average of the policy's own output (runs/r1/mean.json)
	Custom		// changed by the visitor
};

/** Scored EQS candidates of one agent, 0 (worst) to 1 (best). */
struct FDEDemoCandidates
{
	TWeakObjectPtr<ADEAgent> Agent;
	TArray<FVector> Places;
	TArray<float> Scores;
};

/**
 * Runs the demo without Python: resets and steps every environment the way the Schola
 * connector does for run_eval.py, with the policy evaluated in the process.
 *
 * Courts 2k (fixed weights) and 2k+1 (learned policy) form pair k: same effective seed,
 * roles and opponent. A pair starts its next match shortly after both of its matches end.
 */
UCLASS(NotPlaceable, Transient)
class ADEDemoDirector : public AActor
{
	GENERATED_BODY()

public:
	ADEDemoDirector();
	static ADEDemoDirector* Get(const UWorld* World);

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void Tick(float DeltaTime) override;

	static constexpr int32 NumPairs = 4;

	// ---- Screens ----
	EDEDemoMode GetMode() const { return Mode; }
	void SetMode(EDEDemoMode NewMode);
	/** Esc: one step back, down to the menu. */
	void Back();
	/** Pair on the comparison screen. */
	int32 GetPair() const { return Pair; }
	void ShowPair(int32 NewPair);
	const UDEGridView* GetGrid() const { return Grid; }
	UDEGridView* GetGrid() { return Grid; }

	// ---- Matches ----
	/** Null until the arena is ready. */
	ADEMatchManager* GetCourt(int32 Env) const;
	static bool IsFixedCourt(int32 Env) { return Env % 2 == 0; }
	/** Restart the shown pair, or every pair when the overview is open. */
	void Restart();
	/** Seconds until the pair's next match, or a negative number while it is being played. */
	float GetNextMatchIn(int32 InPair) const { return Pairs[InPair].NextIn; }
	void TogglePause();
	bool IsPaused() const;
	void CycleSpeed();
	int32 GetSpeed() const { return Speed; }
	void CycleTier();
	int32 GetTier() const { return Tier; }
	void CycleQuality();
	int32 GetQuality() const { return Quality; }

	// ---- Weights ----
	EDEFixedWeights GetFixedWeights() const { return Fixed; }
	void CycleFixedWeights();
	void SetFixedWeight(int32 Class, int32 Index, float Value);
	bool IsPolicyReady() const { return Policy.IsReady(); }

	bool AreCandidatesShown() const { return bShowCandidates; }
	void ToggleCandidates();
	const FDEDemoCandidates& GetCandidates(int32 Side) const { return Candidates[Side]; }

	bool IsKorean() const { return bKorean; }
	void ToggleLanguage();

	// ---- Sound ----
	/** An interface sound. */
	void PlaySound(EDESound Sound) const;
	void ToggleSound();
	bool IsSoundOn() const;

private:
	struct FCourt
	{
		TWeakObjectPtr<ADEScholaEnvironment> Env;
		/** Observation of each policy-driven agent after the last step. */
		TMap<FString, TArray<float>> Observations;
		float Since = 0.f;
		bool bPlaying = false;
	};
	struct FPair
	{
		int32 Game = 0;
		float NextIn = -1.f;
		double StartedAt = -10.0;
	};

	void FindCourts();
	void StartPair(int32 InPair);
	void StepCourt(int32 Index);
	void UpdateCandidates();
	void UpdateMenuCamera(float DeltaTime);
	void ApplyFixedWeights();
	void RunTour(float DeltaTime);
	/** Press every control the way a visitor would. False while there is more to do. */
	bool CheckInput(TFunctionRef<void(const FString&)> Report);
	ADESpectatorController* GetController() const;

	UPROPERTY()
	TArray<TObjectPtr<UNNEModelData>> Models;

	UPROPERTY()
	TObjectPtr<UDEGridView> Grid;

	UPROPERTY()
	TObjectPtr<UDEDemoSound> Sound;

	FDEDemoPolicy Policy;
	TSharedPtr<SDEDemoScreen> Screen;
	TArray<FCourt> Courts;
	FPair Pairs[NumPairs];
	FDEDemoCandidates Candidates[2];

	EDEDemoMode Mode = EDEDemoMode::Menu;
	EDEFixedWeights Fixed = EDEFixedWeights::HandSet;
	/** [role][weight], what the fixed side sends. */
	TArray<float> FixedWeights[FDEDemoPolicy::NumRoles];
	int32 Pair = 0;
	int32 Tier = 3;
	int32 Speed = 1;
	int32 Quality = 2;
	/** Seconds between policy steps, from the map's connector: the interval the evaluation used. */
	float StepInterval = 0.3f;
	float CandidateAge = 0.f;
	float Orbit = 0.f;
	bool bShowCandidates = true;
	bool bKorean = true;

	// -DemoTour=<folder>: walk through the screens, save pictures and a report, then quit.
	FString TourFolder;
	double TourStart = 0.0;
	int32 TourStep = 0;
	int32 TourFrames = 0;
	double TourMark = 0.0;
	int32 CheckStep = 0;
	int32 ChecksPassed = 0;
	int32 CheckedGame = 0;
	double CheckedAt = 0.0;
	bool bCheckActed = false;
	bool bInputChecked = false;
	// -DemoDump=<file>: every observation with the weights the engine computed for it.
	TUniquePtr<FArchive> Dump;
};

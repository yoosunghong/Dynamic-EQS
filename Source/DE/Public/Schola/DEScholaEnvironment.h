// DEScholaEnvironment.h - Schola 2.0.1 multi-agent training environment

#pragma once

#include "CoreMinimal.h"
#include "Schola/DynamicEQSEnvironmentActor.h"   // base class (provides IMultiAgentScholaEnvironment)
#include "TrainingDataTypes/AgentState.h"
#include "Common/InteractionDefinition.h"
#include "Core/DETrainingGameMode.h"
#include "Types/DEGameStateTypes.h"
#include "DEScholaEnvironment.generated.h"


class UDEScholaAgent;
class UDEEpisodeManagerComponent;
class ADETrainer;
class ADEMatchManager;
class ADESpawnArea;
class ADEPickupBase;
class ADEAgent;



DECLARE_DYNAMIC_MULTICAST_DELEGATE(FOnScholaEnvironmentInitialized);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnEnvMatchStateChanged, EDEMatchState, NewState);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_ThreeParams(FOnEnvScoreUpdated, int32, TeamID, int32, NewScore, FString, Reason);

/**
 * Schola 2.0.1 Multi-Agent Training Environment
 *
 * Each ADEScholaEnvironment instance owns ALL game logic for one 5v5 arena.
 * Inherits from ADynamicEQSEnvironmentActor, which provides the IMultiAgentScholaEnvironment
 * implementation, agent registration, GymConnectorManager integration, and default
 * step/reset/init behaviour. Only project-specific overrides are defined here.
 */
UCLASS()
class DE_API ADEScholaEnvironment : public ADynamicEQSEnvironmentActor
{
	GENERATED_BODY()

public:
	ADEScholaEnvironment();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void Tick(float DeltaTime) override;


	//==========================================================================
	// IMultiAgentScholaEnvironment INTERFACE — project overrides
	//==========================================================================

	virtual void InitializeEnvironment_Implementation(TMap<FString, FInteractionDefinition>& OutAgentDefinitions) override;
	virtual void Reset_Implementation(TMap<FString, FInitialAgentState>& OutAgentState) override;
	virtual void Step_Implementation(const TMap<FString, FInstancedStruct>& InActions, TMap<FString, FAgentState>& OutAgentStates) override;
	virtual void SeedEnvironment_Implementation(int Seed) override;
	/**
	 * Evaluation-only reset options (sent by the Python evaluator, never by training):
	 *   EvalMode     "1" enables the options below, "0" restores training behaviour
	 *   PairId       opaque label echoed back in info (identifies paired matches)
	 *   RolePhase    0..2 — slot i plays [Strike, Vanguard, Support][(i + phase) % 3]
	 *   OpponentTier 0..3 — scripted opponent difficulty tier
	 * Schola applies options before Reset(), so they take effect on that reset.
	 */
	virtual void SetEnvironmentOptions_Implementation(const TMap<FString, FString>& Options) override;

	FORCEINLINE bool           IsEvalMode() const           { return bEvalMode; }
	FORCEINLINE const FString& GetEvalPairId() const        { return EvalPairId; }
	FORCEINLINE int32          GetEvalRolePhase() const     { return EvalRolePhase; }
	FORCEINLINE int32          GetEvalOpponentTier() const  { return EvalOpponentTier; }
	FORCEINLINE bool           HasBeenSeeded() const        { return bSeeded; }
	FORCEINLINE int32          GetLastRawSeed() const       { return LastRawSeed; }
	FORCEINLINE int32          GetLastEffectiveSeed() const { return LastEffectiveSeed; }


	//==========================================================================
	// MATCH MANAGEMENT
	//==========================================================================

	UFUNCTION(BlueprintCallable, Category = "Schola|Match")
	void StartMatch();

	UFUNCTION(BlueprintCallable, Category = "Schola|Match")
	void EndMatch(EDEMatchState WinnerState, int32 WinningTeamID = -1);

	/** Delegate callback from ADEMatchManager::OnMatchConditionMet */
	UFUNCTION()
	void OnMatchConditionReceived(EDEMatchState WinnerState, int32 WinningTeamID);

	UFUNCTION(BlueprintPure, Category = "Schola|Match")
	EDEMatchState GetMatchState() const { return CurrentMatchState; }

	UFUNCTION(BlueprintPure, Category = "Schola|Match")
	float GetMatchTimer() const;

	UFUNCTION(BlueprintPure, Category = "Schola|Match")
	float GetTimeRemaining() const;


	//=========================================
	// GETTERS
	//=========================================

	UFUNCTION(BlueprintPure, Category = "Schola")
	FORCEINLINE ADEMatchManager*	GetMatchManager() const { return OwnedMatchManager; }

	UFUNCTION(BlueprintPure, Category = "Schola|Random")
	FORCEINLINE FRandomStream&		GetRandomStream()		{ return EnvRandomStream; }



public:
	//=========================================
	// COMPONENTS
	//=========================================

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Schola|Components")
	UDEEpisodeManagerComponent* EpisodeManager;


	//=========================================
	// OWNED ACTORS
	//=========================================

	UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category = "Schola|Owned")
	ADEMatchManager* OwnedMatchManager = nullptr;


	//=========================================
	// MATCH CONFIGURATION
	//=========================================

	UPROPERTY(EditAnywhere, Category = "Schola|Match")
	bool bAutoStartMatch = true;


	//=========================================
	// TRAINING CONFIGURATION
	//=========================================

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Schola|Config")
	bool bTrainingMode = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Schola|Config")
	bool bAutoDiscoverAgents = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Schola|Config")
	TSubclassOf<ADETrainer> TrainerClass;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Schola|Config")
	bool bAutoSpawnTrainers = true;


	//=========================================
	// STATE
	//=========================================

	UPROPERTY(BlueprintReadOnly, Category = "Schola|State")
	bool bServerRunning;

	bool bAgentsRegistered;
	bool bEnvironmentInitialized = false;

	UPROPERTY(BlueprintReadOnly, Category = "Schola|State")
	bool bTrainingActive;

	UPROPERTY()
	TArray<ADETrainer*> SpawnedTrainers;

	/** Maps trainer-keyed agent IDs (populated in InitializeEnvironment). */
	TMap<FString, ADETrainer*> AgentTrainerMap;



protected:
	//=========================================
	// MATCH RUNTIME STATE
	//=========================================

	UPROPERTY(BlueprintReadOnly, Category = "Schola|Match|State")
	EDEMatchState CurrentMatchState = EDEMatchState::WaitingToStart;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Schola|Random")
	FRandomStream EnvRandomStream;

	bool bMatchEnded = false;

	/** Evaluation options from the last SetEnvironmentOptions() call */
	bool    bEvalMode = false;
	FString EvalPairId;
	int32   EvalRolePhase = -1;
	int32   EvalOpponentTier = -1;

	/** Seed bookkeeping so the evaluator can verify what the engine applied */
	bool  bSeeded = false;
	int32 LastRawSeed = 0;
	int32 LastEffectiveSeed = 0;

private:
	/**
	 * Idempotent: sets EnvID on OwnedMatchManager, initialises capture points,
	 * and binds OnMatchConditionMet. Safe to call from both BeginPlay and
	 * InitializeEnvironment regardless of ordering.
	 */
	void EnsureMatchManagerReady();
	bool bMatchManagerReady = false;


public:
	//=========================================
	// Delegates
	//=========================================
	FOnScholaEnvironmentInitialized OnScholaEnvironmentInitialized_Delegate;

	UPROPERTY(BlueprintAssignable, Category = "Schola|Events")
	FOnEnvMatchStateChanged OnEnvMatchStateChanged;

	UPROPERTY(BlueprintAssignable, Category = "Schola|Events")
	FOnEnvScoreUpdated OnEnvScoreUpdated;
};

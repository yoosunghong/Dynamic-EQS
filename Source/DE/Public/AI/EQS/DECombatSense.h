// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "EnvironmentQuery/EnvQueryTest.h"
#include "DECombatSense.generated.h"

class ADEAgent;

/**
 * Combat sense: movement sees enemies along the line the attack uses, hears of them from
 * teammates, and values places it can shoot from. On in the demo only, and only together with
 * DEStableMovement. -CombatSense=0 or 1 overrides that; training and evaluation leave it off.
 * The policy's observation does not change.
 */
namespace DECombatSense
{
	bool IsEnabled();

	/** Height of the sight line above an actor's centre, as in UDEGA_Attack::FindBestEnemy and the observer. */
	constexpr float EyeHeight = 90.f;

	/** Clear line between two actor centres, both raised to eye height. */
	bool HasClearShot(const UWorld* World, const FVector& From, const FVector& To);

	/** Living enemies within the agent's vision range that it or a living teammate has in sight. */
	void GetKnownEnemies(const ADEAgent& Agent, TArray<FVector>& Out);

	/**
	 * Worth of a place for shooting, 0 to 1. Half is for a clear shot in range, half for getting
	 * into range compared with Now, the agent's present distance: full marks for 5 m closer, one step.
	 */
	DE_API float ScorePlace(float Distance, float Now, float WeaponRange, bool bClearShot);

	/** Weight of that worth next to the seven tactical weights (each -1 to 1). Same for every agent. */
	constexpr float EngageWeight = 0.4f;
}

/** Scores places by DECombatSense::ScorePlace. Skipped for agents that cannot attack or are taking a point. */
UCLASS()
class DE_API UDEEnvQueryTest_Engage : public UEnvQueryTest
{
	GENERATED_BODY()

public:
	UDEEnvQueryTest_Engage(const FObjectInitializer& ObjectInitializer = FObjectInitializer::Get());
	virtual void RunTest(FEnvQueryInstance& QueryInstance) const override;
};

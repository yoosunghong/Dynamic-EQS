// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "EnvironmentQuery/Generators/EnvQueryGenerator_ProjectedPoints.h"
#include "DEStableMovement.generated.h"

class ADEAgent;
class UEnvQuery;

/**
 * Adds two places to what another generator produces: where the agent stands, and where it is
 * already walking. Both are then scored by the same tests as every other candidate.
 */
UCLASS()
class DE_API UDEEnvQueryGenerator_KeepPlace : public UEnvQueryGenerator_ProjectedPoints
{
	GENERATED_BODY()

public:
	virtual void GenerateItems(FEnvQueryInstance& QueryInstance) const override;

	UPROPERTY()
	TObjectPtr<UEnvQueryGenerator> Inner;
};

/**
 * Stable movement: an agent does not turn round, or step back to where it has just been, for a
 * place that scores only slightly better. Small gains that lead somewhere new are still taken:
 * the candidates reach 5 m, so that is how an agent gets round an obstacle.
 * On in the demo only. -StableMovement=0 or 1 overrides that; training and evaluation leave it off.
 */
namespace DEStableMovement
{
	bool IsEnabled();

	/** Share of the candidates' score range by which a new place has to win. */
	constexpr float Margin = 0.15f;
	constexpr int32 NumRecent = 8;

	enum class EDecision : uint8 { Go, Keep, Hold };

	/**
	 * Destination: where the agent is walking, unset when it stands still. Recent: where it has been.
	 * Go: walk to Places[OutPlace]. Keep: carry on. Hold: stand still.
	 */
	DE_API EDecision Choose(const TArray<FVector>& Places, const TArray<float>& Scores, const FVector& Here,
		const TOptional<FVector>& Destination, const TArray<FVector>& Recent, int32& OutPlace);

	/** A copy of the query that also scores the two places above and drops unreachable ones. The asset is not changed. */
	UEnvQuery* MakeQuery(UEnvQuery* Source);
}

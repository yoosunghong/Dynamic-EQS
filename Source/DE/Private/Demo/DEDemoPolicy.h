// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"

class UNNEModelData;
namespace UE::NNE { class IModelInstanceCPU; }

/**
 * The evaluated checkpoint, one network per role, run on the CPU through NNE.
 * Same contract as run_eval.py: one 226-value observation in, seven weights out,
 * deterministic, clamped to [-1, 1]. tools/demo/verify_policy.py compares the two.
 */
class FDEDemoPolicy
{
public:
	static constexpr int32 NumRoles = 3;
	static constexpr int32 ObsDim = 226;
	static constexpr int32 RoleOffset = 223;

	/** Models in role order: Strike, Vanguard, Support. False leaves the policy unusable. */
	bool Load(TConstArrayView<TObjectPtr<UNNEModelData>> Models);
	bool IsReady() const { return bReady; }

	/** Role from the one-hot at the end of the observation, or INDEX_NONE if it is not a clean one. */
	static int32 RoleOf(const TArray<float>& Observation);
	bool Run(int32 Role, const TArray<float>& Observation, TArray<float>& OutWeights) const;

private:
	TSharedPtr<UE::NNE::IModelInstanceCPU> Nets[NumRoles];
	bool bReady = false;
};

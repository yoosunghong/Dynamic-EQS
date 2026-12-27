// Copyright Epic Games, Inc. All Rights Reserved.

#include "DEDemoPolicy.h"
#include "NNE.h"
#include "NNEModelData.h"
#include "NNERuntimeCPU.h"
#include "Types/DEEQSTypes.h"

bool FDEDemoPolicy::Load(TConstArrayView<TObjectPtr<UNNEModelData>> Models)
{
	bReady = false;
	const TWeakInterfacePtr<INNERuntimeCPU> Runtime = UE::NNE::GetRuntime<INNERuntimeCPU>(TEXT("NNERuntimeORTCpu"));
	if (!Runtime.IsValid() || Models.Num() != NumRoles) return false;

	for (int32 Role = 0; Role < NumRoles; ++Role)
	{
		if (!Models[Role]) return false;
		const TSharedPtr<UE::NNE::IModelCPU> Model = Runtime->CreateModelCPU(Models[Role]);
		Nets[Role] = Model ? Model->CreateModelInstanceCPU() : nullptr;
		const UE::NNE::FTensorShape Shape = UE::NNE::FTensorShape::Make({ 1u, static_cast<uint32>(ObsDim) });
		if (!Nets[Role] || Nets[Role]->SetInputTensorShapes({ Shape }) != UE::NNE::EResultStatus::Ok) return false;
	}
	bReady = true;
	return true;
}

int32 FDEDemoPolicy::RoleOf(const TArray<float>& Observation)
{
	if (Observation.Num() != ObsDim) return INDEX_NONE;
	int32 Found = INDEX_NONE;
	for (int32 Role = 0; Role < NumRoles; ++Role)
	{
		const float Value = Observation[RoleOffset + Role];
		if (Value == 1.f && Found == INDEX_NONE) Found = Role;
		else if (Value != 0.f) return INDEX_NONE;
	}
	return Found;
}

bool FDEDemoPolicy::Run(int32 Role, const TArray<float>& Observation, TArray<float>& OutWeights) const
{
	if (!bReady || Role < 0 || Role >= NumRoles || Observation.Num() != ObsDim) return false;

	OutWeights.SetNumUninitialized(FDEEQSWeightParameters::NumWeights);
	const UE::NNE::FTensorBindingCPU In{ const_cast<float*>(Observation.GetData()), Observation.Num() * sizeof(float) };
	const UE::NNE::FTensorBindingCPU Out{ OutWeights.GetData(), OutWeights.Num() * sizeof(float) };
	if (Nets[Role]->RunSync({ In }, { Out }) != UE::NNE::EResultStatus::Ok) return false;

	for (float& Weight : OutWeights)
	{
		if (!FMath::IsFinite(Weight)) return false;
		Weight = FMath::Clamp(Weight, -1.f, 1.f);
	}
	return true;
}

// Copyright Epic Games, Inc. All Rights Reserved.

#include "EQS/DynamicEQSExecutor.h"
#include "DynamicEQS.h"
#include "EnvironmentQuery/EnvQueryManager.h"
#include "GameFramework/Actor.h"
#include "Engine/World.h"

UDynamicEQSExecutor::UDynamicEQSExecutor()
{
	PrimaryComponentTick.bCanEverTick = false;
}

void UDynamicEQSExecutor::BeginPlay()
{
	Super::BeginPlay();
	UE_LOG(LogDynamicEQS, Log, TEXT("DynamicEQSExecutor: Ready on '%s'."), *GetOwner()->GetName());
}

void UDynamicEQSExecutor::ApplyWeightsToRequest(FEnvQueryRequest& Request)
{
	const TArray<float>& WeightArray = CurrentWeights.Weights;
	for (int32 i = 0; i < WeightArray.Num(); ++i)
	{
		FName ParamName = (WeightParamNames.IsValidIndex(i) && !WeightParamNames[i].IsNone())
			? WeightParamNames[i]
			: *FString::Printf(TEXT("Weight%d"), i);

		Request.SetFloatParam(ParamName, WeightArray[i] * WeightScaleFactor);
	}
}

void UDynamicEQSExecutor::SetWeights(const FDynamicEQSWeightParameters& InWeights)
{
	CurrentWeights = InWeights;
}

FVector UDynamicEQSExecutor::GetLastResult() const
{
	return LastQueryResult;
}

void UDynamicEQSExecutor::ExecuteQuery(FOnDynamicEQSQueryComplete OnComplete)
{
	if (!QueryTemplate)
	{
		UE_LOG(LogDynamicEQS, Warning, TEXT("DynamicEQSExecutor: No QueryTemplate set on '%s'."), *GetOwner()->GetName());
		OnComplete.ExecuteIfBound(TOptional<FVector>());
		return;
	}

	UEnvQueryManager* QueryManager = UEnvQueryManager::GetCurrent(GetWorld());
	if (!QueryManager)
	{
		UE_LOG(LogDynamicEQS, Warning, TEXT("DynamicEQSExecutor: Could not get UEnvQueryManager."));
		OnComplete.ExecuteIfBound(TOptional<FVector>());
		return;
	}

	PendingCallback = OnComplete;

	FEnvQueryRequest QueryRequest(QueryTemplate, GetOwner());

	ApplyWeightsToRequest(QueryRequest);

	QueryRequest.Execute(EEnvQueryRunMode::SingleResult, this,
		&UDynamicEQSExecutor::OnQueryFinished);
}

TOptional<FVector> UDynamicEQSExecutor::ExecuteQuerySynchronous()
{
	if (!QueryTemplate)
	{
		UE_LOG(LogDynamicEQS, Warning, TEXT("DynamicEQSExecutor: No QueryTemplate set (sync query)."));
		return TOptional<FVector>();
	}

	UEnvQueryManager* QueryManager = UEnvQueryManager::GetCurrent(GetWorld());
	if (!QueryManager)
	{
		return TOptional<FVector>();
	}

	FEnvQueryRequest QueryRequest(QueryTemplate, GetOwner());
	ApplyWeightsToRequest(QueryRequest);

	TSharedPtr<FEnvQueryResult> Result = QueryManager->RunInstantQuery(QueryRequest,
		EEnvQueryRunMode::SingleResult);

	if (Result.IsValid() && Result->IsSuccessful() && Result->Items.Num() > 0)
	{
		FVector BestLoc = Result->GetItemAsLocation(0);
		LastQueryResult = BestLoc;
		return TOptional<FVector>(BestLoc);
	}

	return TOptional<FVector>();
}

bool UDynamicEQSExecutor::ProbeAllItems(const TArray<float>& InWeights, TArray<FVector>& OutLocations,
	TArray<float>& OutScores, TArray<FName>& OutParamNames, TArray<float>& OutParamValues)
{
	OutLocations.Reset();
	OutScores.Reset();
	OutParamNames.Reset();
	OutParamValues.Reset();

	UEnvQueryManager* QueryManager = UEnvQueryManager::GetCurrent(GetWorld());
	if (!QueryTemplate || !QueryManager)
	{
		return false;
	}

	// Same request construction as ExecuteQuerySynchronous, through the same function.
	const FDynamicEQSWeightParameters Saved = CurrentWeights;
	CurrentWeights = FDynamicEQSWeightParameters(InWeights);
	FEnvQueryRequest QueryRequest(QueryTemplate, GetOwner());
	ApplyWeightsToRequest(QueryRequest);
	CurrentWeights = Saved;

	for (int32 i = 0; i < InWeights.Num(); ++i)
	{
		OutParamNames.Add((WeightParamNames.IsValidIndex(i) && !WeightParamNames[i].IsNone())
			? WeightParamNames[i]
			: FName(*FString::Printf(TEXT("Weight%d"), i)));
		OutParamValues.Add(InWeights[i] * WeightScaleFactor);
	}

	TSharedPtr<FEnvQueryResult> Result = QueryManager->RunInstantQuery(QueryRequest, EEnvQueryRunMode::AllMatching);
	if (!Result.IsValid() || !Result->IsSuccessful())
	{
		return false;
	}
	for (int32 i = 0; i < Result->Items.Num(); ++i)
	{
		OutLocations.Add(Result->GetItemAsLocation(i));
		OutScores.Add(Result->GetItemScore(i));
	}
	return OutLocations.Num() > 0;
}

void UDynamicEQSExecutor::OnQueryFinished(TSharedPtr<FEnvQueryResult> Result)
{
	TOptional<FVector> OutLoc;

	if (Result.IsValid() && Result->IsSuccessful() && Result->Items.Num() > 0)
	{
		FVector BestLoc = Result->GetItemAsLocation(0);
		LastQueryResult = BestLoc;
		OutLoc = BestLoc;
	}
	else
	{
		UE_LOG(LogDynamicEQS, Verbose, TEXT("DynamicEQSExecutor: Query returned no results."));
	}

	PendingCallback.ExecuteIfBound(OutLoc);
	PendingCallback.Unbind();
}

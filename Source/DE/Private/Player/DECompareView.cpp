// Copyright Epic Games, Inc. All Rights Reserved.

#include "DECompareView.h"
#include "Actors/DECapturePoint.h"
#include "Characters/DEAgent.h"
#include "Components/DEScriptedAIComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/GameViewportClient.h"
#include "Engine/SceneCapture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "EngineUtils.h"
#include "Schola/DEScholaEnvironment.h"
#include "Team/DEMatchManager.h"

namespace
{
	constexpr int32 BlueTeam = 1;

	/** "Demo|manual|3" -> { manual, 3 } */
	bool ReadDemoLabel(const ADEMatchManager* Court, FString& Arm, int32& Pair)
	{
		for (const ADEScholaEnvironment* Env : TActorRange<ADEScholaEnvironment>(Court->GetWorld()))
		{
			if (Env->GetMatchManager() != Court) continue;
			TArray<FString> Parts;
			Env->GetEvalPairId().ParseIntoArray(Parts, TEXT("|"));
			if (!Env->IsEvalMode() || Parts.Num() != 3 || Parts[0] != TEXT("Demo")) return false;
			Arm = Parts[1];
			Pair = FCString::Atoi(*Parts[2]);
			return true;
		}
		return false;
	}
}

TArray<ADEMatchManager*> DECourts::All(const UWorld* World)
{
	TArray<ADEMatchManager*> Courts;
	for (ADEMatchManager* Court : TActorRange<ADEMatchManager>(World))
	{
		Courts.Add(Court);
	}
	Courts.Sort([](const ADEMatchManager& A, const ADEMatchManager& B) { return A.GetEnvID() < B.GetEnvID(); });
	return Courts;
}

void DECourts::HideWorld(const UWorld* World, bool bHide)
{
	UGameViewportClient* Viewport = World ? World->GetGameViewport() : nullptr;
	if (!Viewport) return;
	FEngineShowFlags& Flags = Viewport->EngineShowFlags;
	Flags = FEngineShowFlags(ESFIM_Game);
	if (!bHide) return;
	Flags.SetStaticMeshes(false);
	Flags.SetInstancedStaticMeshes(false);
	Flags.SetSkeletalMeshes(false);
	Flags.SetParticles(false);
	Flags.SetTranslucency(false);
	Flags.SetDecals(false);
	Flags.SetLighting(false);
	Flags.SetDynamicShadows(false);
	Flags.SetGlobalIllumination(false);
	Flags.SetAtmosphere(false);
	Flags.SetCloud(false);
	Flags.SetFog(false);
	Flags.SetVolumetricFog(false);
	Flags.SetPostProcessing(false);
}

EDEWeightSource DECourts::SourceOf(const ADEMatchManager* Court)
{
	if (!Court) return EDEWeightSource::None;

	FString Arm;
	int32 Pair;
	if (ReadDemoLabel(Court, Arm, Pair))
	{
		return Arm == TEXT("manual") ? EDEWeightSource::HandSet
			: Arm == TEXT("dynamic") ? EDEWeightSource::Dynamic : EDEWeightSource::Other;
	}

	bool bAny = false;
	bool bHandSet = true;
	for (const ADEAgent* Agent : Court->GetAllAgents())
	{
		if (!IsValid(Agent) || Agent->GetTeamID_Implementation() != BlueTeam) continue;
		const TArray<float> Used = Agent->GetEQSWeights().ToArray();
		const TArray<float> Fixed = UDEScriptedAIComponent::GetBaseWeights(Agent->GetCommandedClass()).ToArray();
		for (int32 i = 0; i < Used.Num(); ++i)
		{
			bAny |= Used[i] != 0.f;
			bHandSet &= FMath::IsNearlyEqual(Used[i], Fixed[i], 1e-3f);
		}
	}
	return !bAny ? EDEWeightSource::None : bHandSet ? EDEWeightSource::HandSet : EDEWeightSource::Other;
}

FVector DECourts::CenterOf(const ADEMatchManager* Court)
{
	FVector Sum = FVector::ZeroVector;
	int32 Num = 0;
	for (const ADECapturePoint* Point : Court->GetCapturePoints())
	{
		if (!IsValid(Point)) continue;
		Sum += Point->GetActorLocation();
		++Num;
	}
	return Num ? Sum / Num : Court->GetActorLocation();
}

int32 DECourts::NumberOf(const ADEAgent* Agent)
{
	const ADEMatchManager* Court = Agent ? Agent->GetMatchManager() : nullptr;
	return Court ? Court->GetAllAgents().IndexOfByKey(Agent) + 1 : 0;
}

float DECourts::ClockOf(const ADEMatchManager* Court)
{
	return Court ? Court->GetFinalMatchTime() + (Court->HasMatchEnded() ? 0.f : Court->GetClockFraction()) : 0.f;
}

void UDECompareView::Open(const ADEMatchManager* Near, const ADEAgent* Agent)
{
	const TArray<ADEMatchManager*> Courts = DECourts::All(GetWorld());
	if (Courts.IsEmpty()) return;

	// Prefer a declared pair, starting with the one the viewer is standing in.
	int32 NearPair = 0;
	FString Arm;
	if (Near) ReadDemoLabel(Near, Arm, NearPair);

	ADEMatchManager* Picked[2] = { nullptr, nullptr };
	const EDEWeightSource Wanted[2] = { EDEWeightSource::HandSet, EDEWeightSource::Dynamic };
	for (int32 Side = 0; Side < 2; ++Side)
	{
		for (ADEMatchManager* Court : Courts)
		{
			if (DECourts::SourceOf(Court) != Wanted[Side]) continue;
			int32 Pair = INDEX_NONE;
			const bool bSamePair = ReadDemoLabel(Court, Arm, Pair) && Pair == NearPair;
			if (!Picked[Side] || bSamePair) Picked[Side] = Court;
			if (bSamePair) break;
		}
	}
	// Nothing to pair up: still show two different courts, labelled with what they run.
	for (int32 Side = 0; Side < 2; ++Side)
	{
		for (ADEMatchManager* Court : Courts)
		{
			if (Picked[Side]) break;
			if (Court != Picked[1 - Side]) Picked[Side] = Court;
		}
	}

	for (int32 Side = 0; Side < 2; ++Side)
	{
		FDECompareSide& S = Sides[Side];
		S.Court = Picked[Side];
		S.bFocused = false;
	}
	Role = Agent ? Agent->GetCommandedClass() : EDEClassType::Strike;
	Point = INDEX_NONE;
	bOpen = true;
	DECourts::HideWorld(GetWorld(), true);
}

void UDECompareView::Close()
{
	if (!bOpen) return;
	bOpen = false;
	for (FDECompareSide& S : Sides)
	{
		if (S.Camera) S.Camera->Destroy();
		S.Camera = nullptr;
		S.Feed = nullptr;
		S.Brush = FSlateBrush();
		S.Court.Reset();
	}
	DECourts::HideWorld(GetWorld(), false);
}

ADEAgent* UDECompareView::GetAgent(int32 Index) const
{
	if (const ADEMatchManager* Court = Sides[Index].Court.Get())
	{
		for (ADEAgent* Agent : Court->GetAllAgents())
		{
			if (IsValid(Agent) && Agent->GetTeamID_Implementation() == BlueTeam && Agent->GetCommandedClass() == Role)
			{
				return Agent;
			}
		}
	}
	return nullptr;
}

void UDECompareView::NextRole()
{
	Role = static_cast<EDEClassType>((static_cast<int32>(Role) + 1) % 3);
	Point = INDEX_NONE;
}

void UDECompareView::Update(float DeltaTime)
{
	if (!bOpen) return;

	const FIntPoint Size(FMath::Clamp(FeedSize.X, 64, 2560), FMath::Clamp(FeedSize.Y, 64, 1440));
	for (int32 Side = 0; Side < 2; ++Side)
	{
		FDECompareSide& S = Sides[Side];
		const ADEMatchManager* Court = S.Court.Get();
		if (!Court) continue;
		S.Source = DECourts::SourceOf(Court);

		if (!S.Camera)
		{
			FActorSpawnParameters Params;
			Params.ObjectFlags |= RF_Transient;
			S.Camera = GetWorld()->SpawnActor<ASceneCapture2D>(Params);
			USceneCaptureComponent2D* Capture = S.Camera->GetCaptureComponent2D();
			Capture->bCaptureEveryFrame = false;
			Capture->bCaptureOnMovement = false;
			Capture->bAlwaysPersistRenderingState = true;
			Capture->CaptureSource = SCS_FinalColorLDR;
			Capture->FOVAngle = 72.f;
			Capture->ShowFlags.SetMotionBlur(false);
			Capture->ShowFlags.SetTemporalAA(true);
		}
		if (!S.Feed || S.Feed->SizeX != Size.X || S.Feed->SizeY != Size.Y)
		{
			S.Feed = NewObject<UTextureRenderTarget2D>(this);
			S.Feed->RenderTargetFormat = RTF_RGBA8_SRGB;
			S.Feed->ClearColor = FLinearColor::Black;
			S.Feed->InitAutoFormat(Size.X, Size.Y);
			S.Feed->UpdateResourceImmediate(true);
			S.Camera->GetCaptureComponent2D()->TextureTarget = S.Feed;
			S.Brush.SetResourceObject(S.Feed);
			S.Brush.ImageSize = FVector2f(Size);
			S.Brush.DrawAs = ESlateBrushDrawType::Image;
		}

		FVector Target = DECourts::CenterOf(Court);
		if (Court->GetCapturePoints().IsValidIndex(Point) && Court->GetCapturePoints()[Point])
		{
			Target = Court->GetCapturePoints()[Point]->GetActorLocation();
		}
		else if (const ADEAgent* Agent = GetAgent(Side))
		{
			// Near a capture point, frame the point and the agent together.
			Target = Agent->GetActorLocation();
			for (const ADECapturePoint* Near : Court->GetCapturePoints())
			{
				if (Near && FVector::DistSquared2D(Near->GetActorLocation(), Target) < FMath::Square(1500.0))
				{
					Target = FMath::Lerp(Near->GetActorLocation(), Agent->GetActorLocation(), 0.35);
					break;
				}
			}
		}
		const bool bCut = !S.bFocused || FVector::DistSquared(S.Focus, Target) > FMath::Square(2500.0);
		S.Focus = bCut ? Target : FMath::VInterpTo(S.Focus, Target, DeltaTime, 4.f);
		S.bFocused = true;

		// Same offset on both courts, so equal positions look equal.
		const FVector Eye = S.Focus + FVector(1130, -335, 1290);
		const FRotator Look = (S.Focus + FVector(-170, 40, 0) - Eye).Rotation();
		S.Camera->SetActorLocationAndRotation(Eye, Look);
		S.Camera->GetCaptureComponent2D()->bCameraCutThisFrame = bCut;
		S.Camera->GetCaptureComponent2D()->CaptureScene();
	}
}

// Copyright Epic Games, Inc. All Rights Reserved.

#include "DEGridView.h"
#include "../Player/DECompareView.h"
#include "Actors/DECapturePoint.h"
#include "Actors/DESpawnArea.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/SceneCapture2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Misc/App.h"
#include "Team/DEMatchManager.h"

bool DEProjectToFeed(const ASceneCapture2D* Camera, float Aspect, const FVector& World, FVector2f& OutUV)
{
	if (!Camera) return false;
	const FVector Local = Camera->GetActorTransform().InverseTransformPosition(World);
	if (Local.X < 10.0) return false;
	const double Half = FMath::Tan(FMath::DegreesToRadians(Camera->GetCaptureComponent2D()->FOVAngle * 0.5));
	OutUV = FVector2f(0.5 + 0.5 * Local.Y / (Local.X * Half), 0.5 - 0.5 * Local.Z / (Local.X * Half) * Aspect);
	return OutUV.X >= 0.f && OutUV.X <= 1.f && OutUV.Y >= 0.f && OutUV.Y <= 1.f;
}

void UDEGridView::Open(const TArray<ADEMatchManager*>& Courts)
{
	Close();
	for (ADEMatchManager* Court : Courts)
	{
		FDEGridCell& Cell = Cells.AddDefaulted_GetRef();
		Cell.Court = Court;

		// Look across the short side, so the long side fills the width.
		FBox Box(ForceInit);
		for (const ADECapturePoint* Point : Court->GetCapturePoints())
		{
			if (IsValid(Point)) Box += Point->GetActorLocation();
		}
		for (int32 Team = 0; Team < 2; ++Team)
		{
			// Not GetTeamSpawnLocation(): that draws from the match's random stream.
			if (const ADESpawnArea* Area = Court->GetTeamConfiguration(Team).DESpawnArea) Box += Area->GetActorLocation();
		}
		const FVector Extent = Box.GetExtent();
		const bool bLongX = Extent.X > Extent.Y;
		const double Reach = FMath::Max(Extent.X, Extent.Y) + 900.0;
		const FVector Away = bLongX ? FVector(0, 1, 0) : FVector(1, 0, 0);
		const FVector Center = DECourts::CenterOf(Court);
		const FVector Eye = Center + (Away * 0.62 + FVector(0, 0, 1)).GetSafeNormal() * Reach * 2.3;

		FActorSpawnParameters Params;
		Params.ObjectFlags |= RF_Transient;
		Cell.Camera = GetWorld()->SpawnActor<ASceneCapture2D>(Eye, (Center - Eye).Rotation(), Params);
		USceneCaptureComponent2D* Capture = Cell.Camera->GetCaptureComponent2D();
		Capture->bCaptureEveryFrame = false;
		Capture->bCaptureOnMovement = false;
		Capture->bAlwaysPersistRenderingState = true;
		Capture->CaptureSource = SCS_FinalColorLDR;
		Capture->FOVAngle = 50.f;
		Capture->ShowFlags.SetMotionBlur(false);
		Capture->ShowFlags.SetLumenReflections(false);
		Capture->ShowFlags.SetVolumetricFog(false);
		Capture->ShowFlags.SetCloud(false);
	}
	Next = 0;
	DECourts::HideWorld(GetWorld(), true);
}

void UDEGridView::Close()
{
	if (!IsOpen()) return;
	for (FDEGridCell& Cell : Cells)
	{
		if (Cell.Camera) Cell.Camera->Destroy();
	}
	Cells.Reset();
	DECourts::HideWorld(GetWorld(), false);
}

void UDEGridView::Update()
{
	const FIntPoint Size(FMath::Clamp(FeedSize.X, 64, 1280), FMath::Clamp(FeedSize.Y, 64, 960));
	// One court per frame when frames are already long; the markers on top move every frame anyway.
	const int32 PerFrame = FApp::GetDeltaTime() > 0.04 ? 1 : 2;
	for (int32 Step = 0; Step < FMath::Min(PerFrame, Cells.Num()); ++Step, ++Next)
	{
		FDEGridCell& Cell = Cells[Next % Cells.Num()];
		if (!Cell.Camera) continue;
		if (!Cell.Feed || Cell.Feed->SizeX != Size.X || Cell.Feed->SizeY != Size.Y)
		{
			Cell.Feed = NewObject<UTextureRenderTarget2D>(this);
			Cell.Feed->RenderTargetFormat = RTF_RGBA8_SRGB;
			Cell.Feed->ClearColor = FLinearColor::Black;
			Cell.Feed->InitAutoFormat(Size.X, Size.Y);
			Cell.Feed->UpdateResourceImmediate(true);
			Cell.Camera->GetCaptureComponent2D()->TextureTarget = Cell.Feed;
			Cell.Brush.SetResourceObject(Cell.Feed);
			Cell.Brush.ImageSize = FVector2f(Size);
			Cell.Brush.DrawAs = ESlateBrushDrawType::Image;
		}
		Cell.Camera->GetCaptureComponent2D()->CaptureScene();
	}
}

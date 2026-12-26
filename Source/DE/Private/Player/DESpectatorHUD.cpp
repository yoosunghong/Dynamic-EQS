// Copyright Epic Games, Inc. All Rights Reserved.

#include "Player/DESpectatorHUD.h"
#include "../UI/SDESpectatorScreen.h"
#include "Actors/DECapturePoint.h"
#include "Components/WidgetComponent.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Texture2D.h"
#include "Player/DESpectatorController.h"
#include "Team/DEMatchManager.h"
#include "UObject/ConstructorHelpers.h"
#include "EngineUtils.h"

ADESpectatorHUD::ADESpectatorHUD()
{
	static ConstructorHelpers::FObjectFinder<UTexture2D> StrikeRed(TEXT("/Game/Game/UI/Spectator/T_Portrait_Strike_Red"));
	static ConstructorHelpers::FObjectFinder<UTexture2D> StrikeBlue(TEXT("/Game/Game/UI/Spectator/T_Portrait_Strike_Blue"));
	static ConstructorHelpers::FObjectFinder<UTexture2D> VanguardRed(TEXT("/Game/Game/UI/Spectator/T_Portrait_Vanguard_Red"));
	static ConstructorHelpers::FObjectFinder<UTexture2D> VanguardBlue(TEXT("/Game/Game/UI/Spectator/T_Portrait_Vanguard_Blue"));
	static ConstructorHelpers::FObjectFinder<UTexture2D> SupportRed(TEXT("/Game/Game/UI/Spectator/T_Portrait_Support_Red"));
	static ConstructorHelpers::FObjectFinder<UTexture2D> SupportBlue(TEXT("/Game/Game/UI/Spectator/T_Portrait_Support_Blue"));
	Portraits = { StrikeRed.Object, StrikeBlue.Object, VanguardRed.Object, VanguardBlue.Object, SupportRed.Object, SupportBlue.Object };
}

void ADESpectatorHUD::BeginPlay()
{
	Super::BeginPlay();

	UGameViewportClient* Viewport = GetWorld()->GetGameViewport();
	ADESpectatorController* Controller = Cast<ADESpectatorController>(PlayerOwner);
	if (!FApp::CanEverRender() || !Viewport || !Controller) return;

	TArray<FSlateBrush> Brushes;
	Brushes.SetNum(6);
	for (int32 i = 0; i < Brushes.Num(); ++i)
	{
		if (Portraits.IsValidIndex(i) && Portraits[i])
		{
			Brushes[i].SetResourceObject(Portraits[i]);
			Brushes[i].ImageSize = FVector2f(256, 256);
		}
		else
		{
			Brushes[i].DrawAs = ESlateBrushDrawType::NoDrawType;
		}
	}
	SAssignNew(Screen, SDESpectatorScreen).Controller(Controller).Portraits(Brushes);
	Viewport->AddViewportWidgetContent(Screen.ToSharedRef(), 10);

	// The score strip and the point tags replace the widgets that float over each court.
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		if (!It->IsA<ADEMatchManager>() && !It->IsA<ADECapturePoint>()) continue;
		It->ForEachComponent<UWidgetComponent>(false, [](UWidgetComponent* Widget) { Widget->SetHiddenInGame(true); });
	}
}

void ADESpectatorHUD::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UGameViewportClient* Viewport = GetWorld() ? GetWorld()->GetGameViewport() : nullptr;
	if (Screen && Viewport)
	{
		Viewport->RemoveViewportWidgetContent(Screen.ToSharedRef());
	}
	Screen.Reset();
	Super::EndPlay(EndPlayReason);
}

void ADESpectatorHUD::SetScreenVisible(bool bVisible)
{
	if (Screen) Screen->SetVisibility(bVisible ? EVisibility::Visible : EVisibility::Hidden);
}

FDEScreenHit ADESpectatorHUD::HitTest(const FVector2D& Pixel) const
{
	return Screen ? Screen->HitTest(Pixel) : FDEScreenHit();
}

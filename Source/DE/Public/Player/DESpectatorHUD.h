// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "DESpectatorHUD.generated.h"

class SDESpectatorScreen;
class UTexture2D;
struct FDEScreenHit;

/**
 * ADESpectatorHUD
 *
 * Puts SDESpectatorScreen on the viewport for ADESpectatorController. The screen reads
 * the live match itself, so nothing is pushed to it here. It is not created when
 * nothing is rendered (headless training and evaluation).
 */
UCLASS()
class DE_API ADESpectatorHUD : public AHUD
{
	GENERATED_BODY()

public:
	ADESpectatorHUD();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	/** What lies under a viewport position in pixels */
	FDEScreenHit HitTest(const FVector2D& Pixel) const;
	void SetScreenVisible(bool bVisible);

	/** Role portraits: Strike, Vanguard, Support, each Red then Blue */
	UPROPERTY(EditAnywhere, Category = "DESpectatorHUD|UI")
	TArray<TObjectPtr<UTexture2D>> Portraits;

private:
	TSharedPtr<SDESpectatorScreen> Screen;
};

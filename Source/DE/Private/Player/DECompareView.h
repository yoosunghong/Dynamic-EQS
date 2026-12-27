// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "Styling/SlateBrush.h"
#include "Types/DEClassTypes.h"
#include "UObject/Object.h"
#include "DECompareView.generated.h"

class ADEAgent;
class ADEMatchManager;
class ASceneCapture2D;
class UTextureRenderTarget2D;

/** Where a court's Blue team gets its EQS weights from. */
enum class EDEWeightSource : uint8 { None, HandSet, Dynamic, Other };

/** Read-only queries about the courts in the level. */
namespace DECourts
{
	TArray<ADEMatchManager*> All(const UWorld* World);
	/** Declared by the driver (PairId "Demo|manual|0"), otherwise read off the weights in use. */
	EDEWeightSource SourceOf(const ADEMatchManager* Court);
	FVector CenterOf(const ADEMatchManager* Court);
	/** 1-based number shown as NPC-04; follows spawn order, so it survives death and respawn. */
	int32 NumberOf(const ADEAgent* Agent);
	/** Match clock with tenths. The clock itself only advances once a second. */
	float ClockOf(const ADEMatchManager* Court);
	/**
	 * Leave the player's own view empty while captured feeds cover it. The view is still rendered:
	 * with UGameViewportClient::bDisableWorldRendering the renderer never finishes a frame, and
	 * every capture leaks (about 0.45 GB a second with two feeds).
	 */
	void HideWorld(const UWorld* World, bool bHide);
}

/** One court on the comparison screen. */
USTRUCT()
struct FDECompareSide
{
	GENERATED_BODY()

	TWeakObjectPtr<ADEMatchManager> Court;
	EDEWeightSource Source = EDEWeightSource::None;
	FVector Focus = FVector::ZeroVector;
	bool bFocused = false;

	UPROPERTY()
	TObjectPtr<ASceneCapture2D> Camera;

	UPROPERTY()
	TObjectPtr<UTextureRenderTarget2D> Feed;

	UPROPERTY()
	FSlateBrush Brush;
};

/**
 * Two courts side by side: hand-set weights on the left, the policy on the right.
 * Owns the two scene captures. The main view is not rendered while it is open.
 */
UCLASS()
class UDECompareView : public UObject
{
	GENERATED_BODY()

public:
	void Open(const ADEMatchManager* Near, const ADEAgent* Agent);
	void Close();
	bool IsOpen() const { return bOpen; }

	/** Move both cameras and render them. */
	void Update(float DeltaTime);
	/** Pixel size of one feed on screen; the render targets follow it. */
	void SetFeedSize(const FIntPoint& Size) { FeedSize = Size; }

	void NextRole();
	/** Hold both cameras on a capture point; the same point again returns to the agent. */
	void TogglePoint(int32 Index) { Point = (Point == Index) ? INDEX_NONE : Index; }

	const FDECompareSide& GetSide(int32 Index) const { return Sides[Index]; }
	/** First Blue agent of the watched role on that side. */
	ADEAgent* GetAgent(int32 Index) const;
	EDEClassType GetRole() const { return Role; }
	int32 GetPoint() const { return Point; }

private:
	UPROPERTY()
	FDECompareSide Sides[2];

	FIntPoint FeedSize = FIntPoint(1280, 710);
	EDEClassType Role = EDEClassType::Strike;
	int32 Point = INDEX_NONE;
	bool bOpen = false;
};

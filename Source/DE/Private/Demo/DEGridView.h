// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "Styling/SlateBrush.h"
#include "UObject/Object.h"
#include "DEGridView.generated.h"

class ADEMatchManager;
class ASceneCapture2D;
class UTextureRenderTarget2D;

/** Where a scene capture puts a world position: (0,0) top left to (1,1) bottom right. */
bool DEProjectToFeed(const ASceneCapture2D* Camera, float Aspect, const FVector& World, FVector2f& OutUV);

/** One court on the overview screen. */
USTRUCT()
struct FDEGridCell
{
	GENERATED_BODY()

	TWeakObjectPtr<ADEMatchManager> Court;

	UPROPERTY()
	TObjectPtr<ASceneCapture2D> Camera;

	UPROPERTY()
	TObjectPtr<UTextureRenderTarget2D> Feed;

	UPROPERTY()
	FSlateBrush Brush;
};

/** All eight courts at once, seen from above. The main view is not rendered while it is open. */
UCLASS()
class UDEGridView : public UObject
{
	GENERATED_BODY()

public:
	/** Courts in the order of the cells. */
	void Open(const TArray<ADEMatchManager*>& Courts);
	void Close();
	bool IsOpen() const { return Cells.Num() > 0; }

	/** Renders a few cells per frame in turn; the interface draws the agents on top every frame. */
	void Update();
	void SetFeedSize(const FIntPoint& Size) { FeedSize = Size; }
	const TArray<FDEGridCell>& GetCells() const { return Cells; }

private:
	UPROPERTY()
	TArray<FDEGridCell> Cells;

	FIntPoint FeedSize = FIntPoint(452, 300);
	int32 Next = 0;
};

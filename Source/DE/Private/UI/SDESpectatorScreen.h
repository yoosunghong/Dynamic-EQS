// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "Styling/SlateBrush.h"
#include "Widgets/SLeafWidget.h"

class ADEAgent;
class ADEMatchManager;
class ADESpectatorController;
class FDEHoloPainter;

/** What a click on the spectator screen does. */
enum class EDEScreenAction : uint8 { None, ViewAgent, OpenCompare, CompareRole, ComparePoint };

struct FDEScreenHit
{
	EDEScreenAction Action = EDEScreenAction::None;
	int32 Value = 0;
};

/**
 * Every spectator screen, drawn directly each frame from live match state:
 * roster and score strip, the selected agent (hologram and bottom panel), the
 * third-person HUD, capture point tags and the two-court comparison.
 *
 * Left clicks go to ADESpectatorController::ClickAt, which asks HitTest() what lies there.
 * All other input falls through to the game viewport.
 */
class SDESpectatorScreen : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SDESpectatorScreen) {}
		SLATE_ARGUMENT(TWeakObjectPtr<ADESpectatorController>, Controller)
		/** Portraits, [role * 2 + team] */
		SLATE_ARGUMENT(TArray<FSlateBrush>, Portraits)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	/** Position in viewport pixels. */
	FDEScreenHit HitTest(const FVector2D& Pixel) const;

	virtual FReply OnMouseButtonDown(const FGeometry& Geometry, const FPointerEvent& Event) override;
	virtual FReply OnMouseButtonDoubleClick(const FGeometry& Geometry, const FPointerEvent& Event) override { return OnMouseButtonDown(Geometry, Event); }
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(1920, 1080); }
	virtual bool ComputeVolatility() const override { return true; }
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& Geometry, const FSlateRect& Culling,
		FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bEnabled) const override;

private:
	struct FRegion
	{
		FBox2f Box;
		FDEScreenHit Hit;
	};

	void AddRegion(const FDEHoloPainter& P, float X, float Y, float W, float H, EDEScreenAction Action, int32 Value = 0) const;

	void DrawRoster(FDEHoloPainter& P, const ADEMatchManager& Court, const ADEAgent* Active) const;
	void DrawScore(FDEHoloPainter& P, const ADEMatchManager& Court) const;
	void DrawPointTags(FDEHoloPainter& P, const ADEMatchManager& Court, const FVector2f& Size, float Unit) const;
	void DrawHologram(FDEHoloPainter& P, const ADEAgent& Agent, float Unit) const;
	void DrawSelectedPanel(FDEHoloPainter& P, const ADEAgent& Agent) const;
	void DrawStatus(FDEHoloPainter& P, const ADEAgent& Agent) const;
	void DrawWeights(FDEHoloPainter& P, const ADEAgent& Agent) const;
	void DrawCompare(FDEHoloPainter& P, const FVector2f& Size) const;

	/** The identity block of the hologram: badge, role, number, health and objective. */
	void DrawIdentity(FDEHoloPainter& P, const ADEAgent& Agent) const;

	bool Project(const FVector& World, FVector2f& OutLocal) const;

	TWeakObjectPtr<ADESpectatorController> Controller;
	TArray<FSlateBrush> Portraits;
	mutable TArray<FRegion> Regions;
	mutable float PixelScale = 1.f;
};

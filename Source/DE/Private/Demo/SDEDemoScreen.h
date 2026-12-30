// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"

class ADEDemoDirector;
class ADESpectatorController;
class FDEHoloPainter;

/**
 * The demo's own layer above the spectator screens: menu, labels and controls of the
 * comparison, the eight-court overview, the experiment results and the help page.
 * Clicks it has no button for go on to the spectator screen below.
 */
class SDEDemoScreen : public SLeafWidget
{
public:
	enum class EAction : uint8 { None, Mode, Quit, Restart, Pause, Speed, Tier, Quality, Language, Weights, Candidates, Pair, Sound, Slider };

	SLATE_BEGIN_ARGS(SDEDemoScreen) {}
		SLATE_ARGUMENT(TWeakObjectPtr<ADEDemoDirector>, Director)
		SLATE_ARGUMENT(TWeakObjectPtr<ADESpectatorController>, Controller)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual FReply OnMouseButtonDown(const FGeometry& Geometry, const FPointerEvent& Event) override;
	virtual FReply OnMouseButtonDoubleClick(const FGeometry& Geometry, const FPointerEvent& Event) override { return OnMouseButtonDown(Geometry, Event); }
	virtual FReply OnMouseMove(const FGeometry& Geometry, const FPointerEvent& Event) override;
	virtual FReply OnMouseButtonUp(const FGeometry& Geometry, const FPointerEvent& Event) override;
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(1920, 1080); }
	virtual bool ComputeVolatility() const override { return true; }
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& Geometry, const FSlateRect& Culling,
		FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bEnabled) const override;

	/** Desktop position of a control on the last frame, for the check run. */
	bool Locate(EAction Action, int32 Value, const FVector2f& Along, FVector2f& OutAbsolute) const;

private:
	struct FRegion
	{
		FBox2f Box;
		EAction Action;
		int32 Value;
	};

	const FRegion* Find(const FVector2f& Local) const;
	bool Do(EAction Action, int32 Value);
	void Drag(const FVector2f& Local);

	const TCHAR* T(const TCHAR* Korean, const TCHAR* English) const;
	bool Hovered(const FDEHoloPainter& P, float X, float Y, float W, float H) const;
	void Region(const FDEHoloPainter& P, float X, float Y, float W, float H, EAction Action, int32 Value = 0) const;
	void Button(FDEHoloPainter& P, float X, float Y, float W, float H, const FString& Label, const TCHAR* Key, EAction Action,
		int32 Value = 0, bool bOn = false) const;
	void Toolbar(FDEHoloPainter& P, float Y, float Height, float Center) const;
	/** A dim page with a title and a way back. */
	void Page(FDEHoloPainter& P, const FVector2f& Size, float Unit, const TCHAR* Title) const;

	void DrawMenu(FDEHoloPainter& P, const FVector2f& Size, float Unit) const;
	void DrawCompare(FDEHoloPainter& P, const FVector2f& Size) const;
	void DrawGrid(FDEHoloPainter& P, const FVector2f& Size, float Unit) const;
	void DrawWatch(FDEHoloPainter& P, const FVector2f& Size, float Unit) const;
	void DrawResults(FDEHoloPainter& P, const FVector2f& Size, float Unit) const;
	void DrawHelp(FDEHoloPainter& P, const FVector2f& Size, float Unit) const;

	TWeakObjectPtr<ADEDemoDirector> Director;
	TWeakObjectPtr<ADESpectatorController> Controller;
	mutable TArray<FRegion> Regions;
	mutable FVector2f Cursor = FVector2f(-1, -1);
	mutable float PixelScale = 1.f;
	int32 Dragged = INDEX_NONE;
	/** Control under the cursor at the last mouse move. */
	EAction HoverAction = EAction::None;
	int32 HoverValue = 0;
};

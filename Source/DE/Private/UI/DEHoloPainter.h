// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "Fonts/SlateFontInfo.h"
#include "Layout/Geometry.h"
#include "Rendering/DrawElements.h"

struct FSlateBrush;

/** Colours shared by the spectator screens, written as they appear on screen (sRGB). */
namespace DEHolo
{
	inline FLinearColor Hex(uint32 RGB, float Alpha = 1.f)
	{
		FLinearColor Color = FLinearColor::FromSRGBColor(FColor((RGB >> 16) & 255, (RGB >> 8) & 255, RGB & 255));
		Color.A = Alpha;
		return Color;
	}

	inline const FLinearColor White  = Hex(0xF1F5FF);
	inline const FLinearColor Muted  = Hex(0xA9B4CC);
	inline const FLinearColor Navy   = Hex(0x0C1424);
	inline const FLinearColor Steel  = Hex(0x35557E);
	inline const FLinearColor Cyan   = Hex(0x7CCBFF);
	inline const FLinearColor Teal   = Hex(0x62F2EA);
	inline const FLinearColor Mint   = Hex(0x74E8DC);
	inline const FLinearColor Gold   = Hex(0xF6C274);
	inline const FLinearColor Violet = Hex(0x9B6BF2);
	inline const FLinearColor Blue   = Hex(0x8FC2FF);
	inline const FLinearColor Red    = Hex(0xFF6E88);

	inline FLinearColor Fade(FLinearColor Color, float Alpha) { Color.A *= Alpha; return Color; }

	/** Team accent used on every spectator screen (-1 = neutral). */
	inline FLinearColor Team(int32 TeamID)
	{
		return TeamID == 0 ? Hex(0xFF5470) : TeamID == 1 ? Hex(0x8A63F5) : Hex(0xC9D3E6);
	}
	inline FLinearColor TeamText(int32 TeamID)
	{
		return TeamID == 0 ? Red : TeamID == 1 ? Blue : Muted;
	}
}

/**
 * Immediate-mode drawing on top of Slate: gradient polygons, glowing lines and
 * text, in design units that are scaled and offset onto the widget.
 */
class FDEHoloPainter
{
public:
	enum class EFont : uint8 { Regular, Medium, Bold, Mono };

	FDEHoloPainter(FSlateWindowElementList& InOut, const FGeometry& InGeometry, int32 InLayer);

	/** Map design space onto the widget: local = Origin + Design * Scale. */
	void SetView(const FVector2f& InOrigin, float InScale, float InAlpha = 1.f);
	FVector2f ToLocal(const FVector2f& Design) const { return Origin + Design * Scale; }

	/** Start a new group that draws over everything before it. */
	void Next() { Layer += 3; }
	int32 GetTopLayer() const { return Layer + 3; }

	/** Convex polygon. One colour, or one per corner for a gradient. */
	void Fill(const TArray<FVector2f>& Points, const FLinearColor& Color);
	void Fill(const TArray<FVector2f>& Points, const TArray<FLinearColor>& Colors);
	void Line(const TArray<FVector2f>& Points, const FLinearColor& Color, float Width = 1.f, float Glow = 0.f);
	/** Colour runs from A at the first point to B at the last. */
	void LineGradient(const TArray<FVector2f>& Points, const FLinearColor& A, const FLinearColor& B, float Width, float Glow = 0.f);
	void Outline(TArray<FVector2f> Points, const FLinearColor& Color, float Width = 1.f, float Glow = 0.f);
	void Ellipse(const FVector2f& Center, const FVector2f& Radius, const FLinearColor& Color, float Width, float Glow = 0.f);

	/** Horizontal bar with round ends. */
	void Bar(float X, float Y, float Width, float Height, const FLinearColor& Color);
	/** [-1, 1] weight on a track, growing from the centre. */
	void Weight(float X, float Y, float Width, float Height, float Value, const FLinearColor& Color, bool bLive = true);

	/** Text centred vertically on Y. Align: 0 left, 0.5 centre, 1 right. Skew leans it like an italic. */
	void Text(float X, float Y, const FString& String, float Pixels, const FLinearColor& Color,
		EFont Font = EFont::Medium, float Align = 0.f, float Skew = 0.f);
	float TextWidth(const FString& String, float Pixels, EFont Font) const;

	void Image(const FSlateBrush& Brush, float X, float Y, float Width, float Height, bool bOpaque = false,
		const FLinearColor& Tint = FLinearColor::White);

	/** Role badge: rounds for Strike, shield for Vanguard, cross for Support. */
	void RoleGlyph(int32 Role, const FVector2f& Center, float Size, const FLinearColor& Color, float Skew = 0.f);
	void Crosshair(const FVector2f& Center, float Radius, const FLinearColor& Color);

	static TArray<FVector2f> Rect(float X, float Y, float W, float H);
	/** Rectangle whose top edge is pushed right by Lean. */
	static TArray<FVector2f> Slant(float X, float Y, float W, float H, float Lean);

private:
	struct FMesh
	{
		TArray<FSlateVertex> Verts;
		TArray<SlateIndex> Indices;
	};

	/** Offset direction at a corner, longer the sharper it is, so that parallel edges stay parallel. */
	static FVector2f Miter(const FVector2f& Before, const FVector2f& At, const FVector2f& After);
	void AddVertex(FMesh& Mesh, const FVector2f& At, const FLinearColor& Color, float Strength) const;
	void Draw(const FMesh& Mesh, int32 InLayer);

	FSlateFontInfo MakeFont(EFont Font, float Pixels) const;

	FSlateWindowElementList& Out;
	const FGeometry& Geometry;
	int32 Layer;
	FVector2f Origin = FVector2f::ZeroVector;
	float Scale = 1.f;
	float Alpha = 1.f;
	FSlateResourceHandle Solid;
	FVector2f SolidUV = FVector2f::ZeroVector;
};

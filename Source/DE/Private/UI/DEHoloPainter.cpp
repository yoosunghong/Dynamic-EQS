// Copyright Epic Games, Inc. All Rights Reserved.

#include "DEHoloPainter.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/SlateRenderer.h"
#include "Styling/CoreStyle.h"
#include "Textures/SlateShaderResource.h"

FDEHoloPainter::FDEHoloPainter(FSlateWindowElementList& InOut, const FGeometry& InGeometry, int32 InLayer)
	: Out(InOut), Geometry(InGeometry), Layer(InLayer)
{
	Solid = FSlateApplication::Get().GetRenderer()->GetResourceHandle(*FCoreStyle::Get().GetBrush("GenericWhiteBox"));
	if (const FSlateShaderResourceProxy* Proxy = Solid.GetResourceProxy())
	{
		SolidUV = FVector2f(Proxy->StartUV) + FVector2f(Proxy->SizeUV) * 0.5f;
	}
}

void FDEHoloPainter::SetView(const FVector2f& InOrigin, float InScale, float InAlpha)
{
	Origin = InOrigin;
	Scale = InScale;
	Alpha = InAlpha;
}

void FDEHoloPainter::Fill(const TArray<FVector2f>& Points, const FLinearColor& Color)
{
	TArray<FLinearColor> Colors;
	Colors.Init(Color, Points.Num());
	Fill(Points, Colors);
}

void FDEHoloPainter::Fill(const TArray<FVector2f>& Points, const TArray<FLinearColor>& Colors)
{
	const int32 Num = Points.Num();
	if (Num < 3 || Num != Colors.Num()) return;

	TArray<FVector2f> Local;
	float Area = 0.f;
	for (const FVector2f& Point : Points) Local.Add(ToLocal(Point));
	for (int32 i = 0; i < Num; ++i) Area += FVector2f::CrossProduct(Local[i], Local[(i + 1) % Num]);
	const float Side = Area > 0.f ? -1.f : 1.f;

	// One pixel of falloff along the edge stands in for anti-aliasing.
	FMesh Mesh;
	for (int32 i = 0; i < Num; ++i)
	{
		const FVector2f Normal = Miter(Local[(i + Num - 1) % Num], Local[i], Local[(i + 1) % Num]) * Side * 0.5f;
		AddVertex(Mesh, Local[i] - Normal, Colors[i], 1.f);
		AddVertex(Mesh, Local[i] + Normal, Colors[i], 0.f);
	}
	for (int32 i = 0; i < Num; ++i)
	{
		const int32 j = (i + 1) % Num;
		if (i >= 2) Mesh.Indices.Append({ SlateIndex(0), SlateIndex(i * 2 - 2), SlateIndex(i * 2) });
		Mesh.Indices.Append({ SlateIndex(i * 2), SlateIndex(i * 2 + 1), SlateIndex(j * 2 + 1),
			SlateIndex(i * 2), SlateIndex(j * 2 + 1), SlateIndex(j * 2) });
	}
	Draw(Mesh, Layer);
}

FVector2f FDEHoloPainter::Miter(const FVector2f& Before, const FVector2f& At, const FVector2f& After)
{
	const FVector2f In = (At - Before).GetSafeNormal();
	const FVector2f Away = (After - At).GetSafeNormal();
	const FVector2f A(-In.Y, In.X);
	const FVector2f B(-Away.Y, Away.X);
	const FVector2f Sum = (A + B).GetSafeNormal();
	return Sum / FMath::Max(FVector2f::DotProduct(Sum, A), 0.38f);
}

void FDEHoloPainter::AddVertex(FMesh& Mesh, const FVector2f& At, const FLinearColor& Color, float Strength) const
{
	Mesh.Verts.Add(FSlateVertex::Make<ESlateVertexRounding::Disabled>(Geometry.GetAccumulatedRenderTransform(), At, SolidUV,
		DEHolo::Fade(Color, Alpha * Strength).ToFColor(true)));
}

void FDEHoloPainter::Draw(const FMesh& Mesh, int32 InLayer)
{
	if (Solid.IsValid())
	{
		FSlateDrawElement::MakeCustomVerts(Out, InLayer, Solid, Mesh.Verts, Mesh.Indices, nullptr, 0, 0);
	}
}

void FDEHoloPainter::Line(const TArray<FVector2f>& Points, const FLinearColor& Color, float Width, float Glow)
{
	LineGradient(Points, Color, Color, Width, Glow);
}

void FDEHoloPainter::LineGradient(const TArray<FVector2f>& Points, const FLinearColor& A, const FLinearColor& B, float Width, float Glow)
{
	const int32 Num = Points.Num();
	if (Num < 2) return;

	TArray<FVector2f> Local;
	for (const FVector2f& Point : Points) Local.Add(ToLocal(Point));
	const bool bLoop = Num > 3 && Local[0].Equals(Local[Num - 1], 0.01f);

	// One mesh across the line: solid core, then a soft falloff on each side.
	const float Half = FMath::Max(Width * Scale, 1.f) * 0.5f;
	const float Reach = Glow * Scale * 1.25f;
	struct FRow { float Offset, Strength; };
	TArray<FRow, TInlineAllocator<8>> Rows;
	if (Glow > 0.f)
	{
		Rows = { { -Half - Reach, 0.f }, { -Half - Reach * 0.4f, 0.10f }, { -Half - 0.5f, 0.34f }, { -Half + 0.4f, 1.f },
			{ Half - 0.4f, 1.f }, { Half + 0.5f, 0.34f }, { Half + Reach * 0.4f, 0.10f }, { Half + Reach, 0.f } };
	}
	else
	{
		Rows = { { -Half - 0.5f, 0.f }, { FMath::Min(-Half + 0.5f, 0.f), 1.f }, { FMath::Max(Half - 0.5f, 0.f), 1.f }, { Half + 0.5f, 0.f } };
	}

	FMesh Mesh;
	int32 Columns = 0;
	auto Column = [&](const FVector2f& At, const FVector2f& Normal, const FLinearColor& Color, float Strength)
	{
		for (const FRow& Row : Rows) AddVertex(Mesh, At + Normal * Row.Offset, Color, Row.Strength * Strength);
		if (Columns++ == 0) return;
		const int32 Now = (Columns - 1) * Rows.Num();
		const int32 Last = Now - Rows.Num();
		for (int32 i = 0; i + 1 < Rows.Num(); ++i)
		{
			Mesh.Indices.Append({ SlateIndex(Last + i), SlateIndex(Last + i + 1), SlateIndex(Now + i + 1),
				SlateIndex(Last + i), SlateIndex(Now + i + 1), SlateIndex(Now + i) });
		}
	};
	const float Cap = FMath::Max(Reach * 0.5f, 0.5f);
	for (int32 i = 0; i < Num; ++i)
	{
		const FVector2f& At = Local[i];
		const FVector2f& Before = i > 0 ? Local[i - 1] : bLoop ? Local[Num - 2] : At;
		const FVector2f& After = i + 1 < Num ? Local[i + 1] : bLoop ? Local[1] : At;
		const FLinearColor Color = FMath::Lerp(A, B, float(i) / (Num - 1));
		if (i == 0 && !bLoop)
		{
			const FVector2f Along = (After - At).GetSafeNormal();
			const FVector2f Normal(-Along.Y, Along.X);
			Column(At - Along * Cap, Normal, Color, 0.f);
			Column(At, Normal, Color, 1.f);
		}
		else if (i + 1 == Num && !bLoop)
		{
			const FVector2f Along = (At - Before).GetSafeNormal();
			const FVector2f Normal(-Along.Y, Along.X);
			Column(At, Normal, Color, 1.f);
			Column(At + Along * Cap, Normal, Color, 0.f);
		}
		else
		{
			Column(At, Miter(Before, At, After), Color, 1.f);
		}
	}
	Draw(Mesh, Layer + 1);
}

void FDEHoloPainter::Outline(TArray<FVector2f> Points, const FLinearColor& Color, float Width, float Glow)
{
	if (Points.Num() < 3) return;
	const FVector2f First = Points[0];
	Points.Add(First);
	Line(Points, Color, Width, Glow);
}

void FDEHoloPainter::Ellipse(const FVector2f& Center, const FVector2f& Radius, const FLinearColor& Color, float Width, float Glow)
{
	TArray<FVector2f> Points;
	for (int32 i = 0; i <= 40; ++i)
	{
		const float Angle = UE_TWO_PI * i / 40;
		Points.Add(Center + FVector2f(FMath::Cos(Angle) * Radius.X, FMath::Sin(Angle) * Radius.Y));
	}
	Line(Points, Color, Width, Glow);
}

void FDEHoloPainter::Bar(float X, float Y, float Width, float Height, const FLinearColor& Color)
{
	if (Width <= 0.f) return;
	const float R = FMath::Min(Width, Height) * 0.5f;
	TArray<FVector2f> Points;
	for (int32 i = 0; i <= 6; ++i)
	{
		const float Angle = -UE_HALF_PI + UE_PI * i / 6;
		Points.Add(FVector2f(X + Width - R + FMath::Cos(Angle) * R, Y + FMath::Sin(Angle) * Height * 0.5f));
	}
	for (int32 i = 0; i <= 6; ++i)
	{
		const float Angle = UE_HALF_PI + UE_PI * i / 6;
		Points.Add(FVector2f(X + R + FMath::Cos(Angle) * R, Y + FMath::Sin(Angle) * Height * 0.5f));
	}
	Fill(Points, Color);
}

void FDEHoloPainter::Weight(float X, float Y, float Width, float Height, float Value, const FLinearColor& Color, bool bLive)
{
	Bar(X, Y, Width, Height * 0.8f, DEHolo::Hex(0x2E4166));
	if (!bLive) return;

	Next();
	const float Center = X + Width * 0.5f;
	const float Reach = FMath::Clamp(Value, -1.f, 1.f) * Width * 0.5f;
	if (FMath::Abs(Reach) < Height * 0.6f)
	{
		const float R = Height * 0.6f;
		TArray<FVector2f> Dot;
		for (int32 i = 0; i < 12; ++i)
		{
			const float Angle = UE_TWO_PI * i / 12;
			Dot.Add(FVector2f(Center + FMath::Cos(Angle) * R, Y + FMath::Sin(Angle) * R));
		}
		Fill(Dot, Color);
		return;
	}
	Bar(FMath::Min(Center, Center + Reach), Y, FMath::Abs(Reach), Height * 1.1f, Color);
	const float Flat = FMath::Min(FMath::Abs(Reach) * 0.5f, Height);
	Fill(Rect(Reach > 0.f ? Center : Center - Flat, Y - Height * 0.55f, Flat, Height * 1.1f), Color);
}

FSlateFontInfo FDEHoloPainter::MakeFont(EFont Font, float Pixels) const
{
	static const FName Faces[] = { "Regular", "Medium", "Bold", "Mono" };
	// Slate sizes are points at 96 dpi.
	return FCoreStyle::GetDefaultFontStyle(Faces[static_cast<int32>(Font)], Pixels * 0.75f);
}

float FDEHoloPainter::TextWidth(const FString& String, float Pixels, EFont Font) const
{
	return FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(String, MakeFont(Font, Pixels)).X;
}

void FDEHoloPainter::Text(float X, float Y, const FString& String, float Pixels, const FLinearColor& Color,
	EFont Font, float Align, float Skew)
{
	if (String.IsEmpty()) return;
	const FSlateFontInfo Info = MakeFont(Font, Pixels);
	const FVector2f Size(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(String, Info));
	const FVector2f Local = ToLocal(FVector2f(X - Size.X * Align, Y - Size.Y * 0.5f));
	const FSlateLayoutTransform Layout(Scale, Local);
	const FPaintGeometry Paint = Skew != 0.f
		? Geometry.ToPaintGeometry(Size, Layout, FSlateRenderTransform(FShear2D::FromShearAngles(FVector2D(-Skew, 0))), FVector2f(0.5f, 0.5f))
		: Geometry.ToPaintGeometry(Size, Layout);
	FSlateDrawElement::MakeText(Out, Layer + 2, Paint, String, Info, ESlateDrawEffect::None, DEHolo::Fade(Color, Alpha));
}

void FDEHoloPainter::Image(const FSlateBrush& Brush, float X, float Y, float Width, float Height, bool bOpaque, const FLinearColor& Tint)
{
	const FPaintGeometry Paint = Geometry.ToPaintGeometry(
		FVector2f(Width, Height) * Scale, FSlateLayoutTransform(ToLocal(FVector2f(X, Y))));
	FSlateDrawElement::MakeBox(Out, Layer + 1, Paint, &Brush,
		bOpaque ? ESlateDrawEffect::IgnoreTextureAlpha : ESlateDrawEffect::None, DEHolo::Fade(Tint, Alpha));
}

void FDEHoloPainter::RoleGlyph(int32 Role, const FVector2f& C, float S, const FLinearColor& Color, float Skew)
{
	auto At = [&](float X, float Y) { return C + FVector2f((X - Y * Skew) * S, Y * S); };
	if (Role == 0)
	{
		for (float X : { -0.62f, 0.f, 0.62f })
		{
			Fill({ At(X - .22f, .55f), At(X - .22f, -.1f), At(X, -.62f), At(X + .22f, -.1f), At(X + .22f, .55f) }, Color);
		}
	}
	else if (Role == 1)
	{
		Fill({ At(0, -.68f), At(.6f, -.45f), At(.55f, .15f), At(0, .7f), At(-.55f, .15f), At(-.6f, -.45f) }, Color);
	}
	else
	{
		Fill({ At(-.2f, -.62f), At(.2f, -.62f), At(.2f, .62f), At(-.2f, .62f) }, Color);
		Fill({ At(-.62f, -.2f), At(.62f, -.2f), At(.62f, .2f), At(-.62f, .2f) }, Color);
	}
}

void FDEHoloPainter::Crosshair(const FVector2f& C, float R, const FLinearColor& Color)
{
	Ellipse(C, FVector2f(R * 0.78f, R * 0.78f), Color, R * 0.11f);
	Ellipse(C, FVector2f(R * 0.36f, R * 0.36f), Color, R * 0.11f);
	Ellipse(C, FVector2f(R * 0.08f, R * 0.08f), Color, R * 0.16f);
	for (const FVector2f& D : { FVector2f(1, 0), FVector2f(-1, 0), FVector2f(0, 1), FVector2f(0, -1) })
	{
		Line({ C + D * R * 0.62f, C + D * R }, Color, R * 0.13f);
	}
}

TArray<FVector2f> FDEHoloPainter::Rect(float X, float Y, float W, float H)
{
	return { FVector2f(X, Y), FVector2f(X + W, Y), FVector2f(X + W, Y + H), FVector2f(X, Y + H) };
}

TArray<FVector2f> FDEHoloPainter::Slant(float X, float Y, float W, float H, float Lean)
{
	return { FVector2f(X + Lean, Y), FVector2f(X + W + Lean, Y), FVector2f(X + W, Y + H), FVector2f(X, Y + H) };
}

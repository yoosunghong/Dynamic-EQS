// Copyright Epic Games, Inc. All Rights Reserved.

#include "SDESpectatorScreen.h"
#include "DEHoloPainter.h"
#include "../Demo/DEDemoDirector.h"
#include "../Player/DECompareView.h"
#include "Actors/DECapturePoint.h"
#include "Characters/DEAgent.h"
#include "GAS/Abilities/DEGA_Attack.h"
#include "Engine/GameViewportClient.h"
#include "Player/DESpectatorController.h"
#include "Team/DEMatchManager.h"
#include "Widgets/SViewport.h"

using namespace DEHolo;
using EFont = FDEHoloPainter::EFont;
using V2 = FVector2f;

namespace
{
	const TCHAR* const WeightNames[] = {
		TEXT("Enemy objective"), TEXT("Allied objective"), TEXT("Cover density"), TEXT("Enemy visibility"),
		TEXT("Ally proximity"), TEXT("Combat range"), TEXT("Assigned objective") };

	int32 RoleOf(const ADEAgent& Agent) { return static_cast<int32>(Agent.GetCommandedClass()); }

	FString RoleName(int32 Role)
	{
		return Role == 0 ? TEXT("STRIKE") : Role == 1 ? TEXT("VANGUARD") : TEXT("SUPPORT");
	}

	FString TeamName(int32 TeamID)
	{
		return TeamID == 0 ? TEXT("RED") : TeamID == 1 ? TEXT("BLUE") : TEXT("NEUTRAL");
	}

	FString NpcName(const ADEAgent& Agent) { return FString::Printf(TEXT("NPC-%02d"), DECourts::NumberOf(&Agent)); }

	FString Signed(float Value)
	{
		return FMath::Abs(Value) < 0.005f ? TEXT("0.00") : FString::Printf(TEXT("%+.2f"), Value);
	}

	float Health(const ADEAgent& Agent) { return Agent.IsAlive() ? FMath::Clamp(Agent.GetHealthPercentage(), 0.f, 1.f) : 0.f; }

	FLinearColor HealthColor(float Percent) { return Percent > 0.5f ? Mint : Percent > 0.25f ? Gold : Red; }

	/** The capture point this agent is assigned to, or null. */
	const ADECapturePoint* Objective(const ADEAgent& Agent)
	{
		const ADEMatchManager* Court = Agent.GetMatchManager();
		return Court && Court->GetCapturePoints().IsValidIndex(Agent.AssignedBaseIndex)
			? Court->GetCapturePoints()[Agent.AssignedBaseIndex] : nullptr;
	}

	/** Slanted health cells; a partly lost cell is partly filled. */
	void HealthCells(FDEHoloPainter& P, float X, float Y, float Width, float Height, int32 Cells, float Percent, float Lean)
	{
		const float Pitch = Width / Cells;
		const float Cell = Pitch - 4.f;
		for (int32 i = 0; i < Cells; ++i)
		{
			P.Fill(FDEHoloPainter::Slant(X + i * Pitch, Y, Cell, Height, Lean), Hex(0x33476B, 0.75f));
			const float Filled = FMath::Clamp(Percent * Cells - i, 0.f, 1.f);
			if (Filled > 0.02f)
			{
				P.Fill(FDEHoloPainter::Slant(X + i * Pitch, Y, Cell * Filled, Height, Lean), HealthColor(Percent));
			}
		}
	}

	/** Dark glass with a violet floor glow and a lit edge. */
	void Glass(FDEHoloPainter& P, const TArray<V2>& Shape, float Opacity = 0.82f, const FLinearColor& Edge = Violet)
	{
		TArray<FLinearColor> Colors;
		float Top = Shape[0].Y, Bottom = Shape[0].Y;
		for (const V2& Point : Shape)
		{
			Top = FMath::Min(Top, Point.Y);
			Bottom = FMath::Max(Bottom, Point.Y);
		}
		for (const V2& Point : Shape)
		{
			Colors.Add(FMath::Lerp(Hex(0x1A2745, Opacity), Hex(0x2C2563, Opacity), (Point.Y - Top) / (Bottom - Top)));
		}
		P.Fill(Shape, Colors);
		TArray<V2> Loop = Shape;
		Loop.Add(Shape[0]);
		P.LineGradient(Loop, Fade(Cyan, 0.9f), Fade(Edge, 0.95f), 1.6f, 7.f);
	}

	/** One line of key hints at the bottom centre. */
	void Hint(FDEHoloPainter& P, float Y, const TCHAR* Text)
	{
		P.Next();
		const float Half = P.TextWidth(Text, 14, EFont::Regular) * 0.5f + 32;
		P.Fill(FDEHoloPainter::Slant(960 - Half, Y - 12, Half * 2 - 8, 24, 8), Hex(0x131D35, 0.62f));
		P.Text(960, Y, Text, 14, Fade(White, 0.85f), EFont::Regular, 0.5f);
	}

	void PointChip(FDEHoloPainter& P, float X, float Y, float W, float H, TCHAR Letter, int32 Owner, float Pixels, bool bFocused = false)
	{
		const TArray<V2> Box = FDEHoloPainter::Rect(X, Y, W, H);
		if (Owner == INDEX_NONE)
		{
			P.Fill(Box, Hex(0x17233D, 0.9f));
			P.Outline(Box, bFocused ? White : Hex(0x53688F), 1.2f);
		}
		else
		{
			const FLinearColor Color = Team(Owner);
			P.Fill(Box, { Color * 0.75f, Color, Color, Color * 0.6f });
			P.Outline(Box, bFocused ? White : FMath::Lerp(Color, White, 0.45f), 1.4f, 9.f);
		}
		P.Text(X + W * 0.5f, Y + H * 0.5f, FString::Chr(Letter), Pixels, White, EFont::Regular, 0.5f);
	}
}

void SDESpectatorScreen::Construct(const FArguments& InArgs)
{
	Controller = InArgs._Controller;
	Portraits = InArgs._Portraits;
	SetCanTick(false);
}

FReply SDESpectatorScreen::OnMouseButtonDown(const FGeometry& Geometry, const FPointerEvent& Event)
{
	if (Event.GetEffectingButton() != EKeys::LeftMouseButton || !Controller.IsValid()) return FReply::Unhandled();
	Controller->ClickAt(Geometry.AbsoluteToLocal(Event.GetScreenSpacePosition()) * Geometry.Scale);
	const TSharedPtr<SViewport> Viewport = Controller->GetWorld()->GetGameViewport()->GetGameViewportWidget();
	return Viewport ? FReply::Handled().SetUserFocus(Viewport.ToSharedRef(), EFocusCause::Mouse) : FReply::Handled();
}

FDEScreenHit SDESpectatorScreen::HitTest(const FVector2D& Pixel) const
{
	const V2 Local = V2(Pixel) / PixelScale;
	for (int32 i = Regions.Num() - 1; i >= 0; --i)
	{
		if (Regions[i].Box.IsInside(Local)) return Regions[i].Hit;
	}
	return FDEScreenHit();
}

void SDESpectatorScreen::AddRegion(const FDEHoloPainter& P, float X, float Y, float W, float H, EDEScreenAction Action, int32 Value) const
{
	Regions.Add({ FBox2f(P.ToLocal(V2(X, Y)), P.ToLocal(V2(X + W, Y + H))), { Action, Value } });
}

bool SDESpectatorScreen::Project(const FVector& World, FVector2f& OutLocal) const
{
	FVector2D Pixel;
	if (!Controller->ProjectWorldLocationToScreen(World, Pixel, true)) return false;
	OutLocal = V2(Pixel) / PixelScale;
	return true;
}

int32 SDESpectatorScreen::OnPaint(const FPaintArgs& Args, const FGeometry& Geometry, const FSlateRect& Culling,
	FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bEnabled) const
{
	Regions.Reset();
	const ADESpectatorController* PC = Controller.Get();
	const V2 Size(Geometry.GetLocalSize());
	if (!PC || Size.X < 1.f || Size.Y < 1.f) return Layer;
	PixelScale = Geometry.Scale;

	FDEHoloPainter P(Out, Geometry, Layer);
	if (PC->IsComparing())
	{
		DrawCompare(P, Size);
		return P.GetTopLayer();
	}

	const ADEMatchManager* Court = PC->GetCourt();
	if (!Court) return Layer;

	// Panels are laid out for 1080p and pinned to the edge they belong to.
	const float Unit = FMath::Min(Size.X / 1920.f, Size.Y / 1080.f);
	const V2 Free = Size - V2(1920, 1080) * Unit;
	const ADEAgent* Viewed = PC->GetObservedCharacter();
	const ADEAgent* Selected = PC->GetSelectedAgent();

	DrawPointTags(P, *Court, Size, Unit);
	if (!Viewed && Selected)
	{
		DrawHologram(P, *Selected, Unit);
	}

	P.SetView(V2(Free.X * 0.5f, 0), Unit);
	DrawScore(P, *Court);
	P.SetView(V2(0, Free.Y * 0.5f), Unit);
	DrawRoster(P, *Court, Viewed ? Viewed : Selected);

	if (Viewed)
	{
		P.SetView(V2(0, Free.Y), Unit);
		DrawStatus(P, *Viewed);
		P.SetView(Free, Unit);
		DrawWeights(P, *Viewed);
		P.SetView(V2(Free.X * 0.5f, Free.Y), Unit);
		P.Next();
		Hint(P, 1056, TEXT("ESC  free camera      RMB  look around      1 2 3  next NPC"));
		return P.GetTopLayer();
	}

	P.SetView(V2(Free.X, 0), Unit);
	P.Next();
	const TArray<V2> Button = FDEHoloPainter::Slant(1640, 26, 236, 48, 18);
	Glass(P, Button);
	P.Text(1668, 50, TEXT("TEAM COMPARE"), 18, White, EFont::Bold, 0.f, 10.f);
	P.Text(1860, 50, TEXT("TAB"), 14, Teal, EFont::Mono, 1.f);
	AddRegion(P, 1640, 26, 254, 48, EDEScreenAction::OpenCompare);

	P.SetView(V2(Free.X * 0.5f, Free.Y), Unit);
	if (Selected)
	{
		DrawSelectedPanel(P, *Selected);
	}
	Hint(P, 1062, TEXT("LMB  select NPC      RMB  look      WASD  move      WHEEL  speed"));
	return P.GetTopLayer();
}

// ---------------------------------------------------------------------------
// Free camera and third person
// ---------------------------------------------------------------------------

void SDESpectatorScreen::DrawRoster(FDEHoloPainter& P, const ADEMatchManager& Court, const ADEAgent* Active) const
{
	constexpr float Left = 24, Width = 262, Row = 60, Pitch = 66;
	float Y = 128;
	for (int32 TeamID : { 1, 0 })
	{
		P.Next();
		P.Fill(FDEHoloPainter::Rect(Left, Y - 4, Width, 24), { Hex(0x131D35, 0.8f), Hex(0x131D35, 0.f), Hex(0x131D35, 0.f), Hex(0x131D35, 0.8f) });
		P.Text(Left + 6, Y + 8, TeamName(TeamID) + TEXT(" TEAM"), 15, TeamText(TeamID), EFont::Bold);
		P.Line({ V2(Left + 104, Y + 9), V2(Left + Width, Y + 9) }, Fade(Team(TeamID), 0.6f), 1.2f);
		Y += 24;

		const TArray<ADEAgent*>& Agents = Court.GetAllAgents();
		for (int32 i = 0; i < Agents.Num(); ++i)
		{
			const ADEAgent* Agent = Agents[i];
			if (!IsValid(Agent) || Agent->GetTeamID_Implementation() != TeamID) continue;

			const bool bActive = Agent == Active;
			const bool bAlive = Agent->IsAlive();
			const float Lit = bAlive ? 1.f : 0.45f;
			const int32 Role = RoleOf(*Agent);
			const TArray<V2> Card = { V2(Left, Y), V2(Left + Width, Y), V2(Left + Width - 16, Y + Row), V2(Left, Y + Row) };
			P.Next();
			P.Fill(Card, { Hex(0x1B2949, 0.86f), Hex(0x15203A, 0.62f), Hex(0x15203A, 0.62f), Fade(FMath::Lerp(Hex(0x1B2949), Team(TeamID), 0.3f), 0.86f) });
			P.Outline(Card, bActive ? Teal : Fade(Steel, 0.8f), bActive ? 2.f : 1.f, bActive ? 8.f : 0.f);
			P.Fill(FDEHoloPainter::Rect(Left, Y, 4, Row), Fade(Team(TeamID), Lit));

			P.Next();
			P.Image(Portraits[Role * 2 + TeamID], Left + 6, Y + 2, Row - 4, Row - 4, false, Fade(White, Lit));
			P.Text(Left + 72, Y + 18, RoleName(Role), 17, Fade(White, Lit), EFont::Bold, 0.f, 8.f);
			P.Text(Left + Width - 14, Y + 18, NpcName(*Agent), 13, Fade(Muted, Lit), EFont::Mono, 1.f);

			const float Percent = Health(*Agent);
			P.Bar(Left + 72, Y + 42, 112, 7, Hex(0x33476B));
			P.Next();
			if (bAlive)
			{
				P.Bar(Left + 72, Y + 42, 112 * FMath::Max(Percent, 0.06f), 7, HealthColor(Percent));
				P.Text(Left + Width - 24, Y + 42, FString::Printf(TEXT("%d%%"), FMath::CeilToInt(Percent * 100)), 13, White, EFont::Mono, 1.f);
			}
			else
			{
				P.Text(Left + Width - 24, Y + 42, TEXT("DOWN"), 13, Red, EFont::Mono, 1.f);
			}
			AddRegion(P, Left, Y, Width, Row, EDEScreenAction::ViewAgent, i);
			Y += Pitch;
		}
		Y += 14;
	}
}

void SDESpectatorScreen::DrawScore(FDEHoloPainter& P, const ADEMatchManager& Court) const
{
	P.Next();
	Glass(P, { V2(690, 18), V2(1230, 18), V2(1196, 104), V2(724, 104) }, 0.78f);
	const int32 Clock = FMath::FloorToInt(DECourts::ClockOf(&Court));
	P.Text(740, 42, TEXT("BLUE"), 18, Blue, EFont::Medium);
	P.Text(862, 42, FString::Printf(TEXT("%03d"), Court.GetFinalTeamScore(1)), 25, White, EFont::Mono, 1.f);
	P.Text(960, 42, FString::Printf(TEXT("%02d:%02d"), Clock / 60, Clock % 60), 24, White, EFont::Mono, 0.5f);
	P.Text(1058, 42, FString::Printf(TEXT("%03d"), Court.GetFinalTeamScore(0)), 25, White, EFont::Mono, 0.f);
	P.Text(1180, 42, TEXT("RED"), 18, Red, EFont::Medium, 1.f);

	const TArray<ADECapturePoint*>& Points = Court.GetCapturePoints();
	for (int32 i = 0; i < Points.Num(); ++i)
	{
		if (!IsValid(Points[i])) continue;
		const float X = 960 + (i - (Points.Num() - 1) * 0.5f) * 90;
		const int32 Gauge = Points[i]->GetGaugeTeam();
		P.Next();
		PointChip(P, X - 38, 66, 26, 26, Points[i]->GetLetter(), Points[i]->GetOwnership(), 16);
		P.Text(X + 36, 74, FString::Printf(TEXT("%d%%"), FMath::RoundToInt(Points[i]->GetCaptureProgress() * 100)), 13,
			Gauge == INDEX_NONE ? Muted : White, EFont::Mono, 1.f);
		P.Bar(X - 6, 89, 42, 5, Hex(0x33476B));
		P.Next();
		P.Bar(X - 6, 89, 42 * Points[i]->GetCaptureProgress(), 5, Team(Gauge));
	}
}

void SDESpectatorScreen::DrawPointTags(FDEHoloPainter& P, const ADEMatchManager& Court, const FVector2f& Size, float Unit) const
{
	FVector Eye;
	FRotator Look;
	Controller->GetPlayerViewPoint(Eye, Look);

	// Far tags first, so a near one covers them.
	TArray<const ADECapturePoint*> Points;
	for (const ADECapturePoint* Point : Court.GetCapturePoints())
	{
		if (IsValid(Point)) Points.Add(Point);
	}
	Points.Sort([&](const ADECapturePoint& A, const ADECapturePoint& B)
	{
		return FVector::DistSquared(Eye, A.GetActorLocation()) > FVector::DistSquared(Eye, B.GetActorLocation());
	});

	for (const ADECapturePoint* Point : Points)
	{
		V2 At;
		const FVector World = Point->GetActorLocation() + FVector(0, 0, 330);
		if (!Project(World, At) || At.X < -200 || At.Y < -100 || At.X > Size.X + 200 || At.Y > Size.Y + 100) continue;

		// The roster owns the left edge.
		if (At.X < 390.f * Unit) continue;

		const float K = Unit * FMath::Clamp(2600.f / FMath::Max(FVector::Dist(Eye, World), 1.f), 0.62f, 1.1f);
		const int32 Owner = Point->GetOwnership();
		const int32 Gauge = Point->GetGaugeTeam();
		const int32 Pushing = Point->GetCapturingTeam();
		const float Progress = Point->GetCaptureProgress();
		const FLinearColor Accent = Team(Gauge);

		FString State;
		FLinearColor StateColor = Muted;
		if (Point->IsContested())           { State = TEXT("CONTESTED"); StateColor = Gold; }
		else if (Pushing == INDEX_NONE)     { State = Owner == INDEX_NONE ? (Progress > 0.f ? TEXT("DECAYING") : TEXT("OPEN")) : TEXT("HELD"); }
		else if (Owner == INDEX_NONE)       { State = TeamName(Pushing) + TEXT(" CAPTURING"); StateColor = TeamText(Pushing); }
		else                                { State = TeamName(Pushing) + TEXT(" ATTACKING"); StateColor = TeamText(Pushing); }

		// 252 x 78, standing on a short stem above the light column.
		P.SetView(At - V2(126, 104) * K, K);
		P.Next();
		P.LineGradient({ V2(126, 78), V2(126, 104) }, Fade(Accent, 0.9f), Fade(Accent, 0.f), 2.f, 4.f);
		Glass(P, { V2(16, 0), V2(252, 0), V2(236, 78), V2(0, 78) }, 0.8f, Accent);
		P.Next();
		PointChip(P, 20, 14, 46, 48, Point->GetLetter(), Owner, 30);
		P.Text(78, 23, TeamName(Owner), 19, Owner == INDEX_NONE ? White : TeamText(Owner), EFont::Bold, 0.f, 8.f);
		P.Text(234, 24, FString::Printf(TEXT("%d%%"), FMath::RoundToInt(Progress * 100)), 25, White, EFont::Bold, 1.f, 8.f);
		P.Fill(FDEHoloPainter::Slant(76, 41, 154, 8, 3), Hex(0x33476B, 0.9f));
		P.Next();
		if (Progress > 0.f) P.Fill(FDEHoloPainter::Slant(76, 41, 154 * Progress, 8, 3), Accent);
		P.Text(76, 62, State, 13, StateColor, EFont::Medium);
	}
}

void SDESpectatorScreen::DrawIdentity(FDEHoloPainter& P, const ADEAgent& Agent) const
{
	// Same coordinates as the hologram artwork (1672 x 941), identity block only.
	const int32 Role = RoleOf(Agent);
	const float Percent = Health(Agent);
	P.RoleGlyph(Role, V2(552, 243), 34, Muted, 0.35f);
	P.Text(613, 239, RoleName(Role), 42, White, EFont::Bold, 0.f, 13.f);
	const float NameEnd = 613 + FMath::Max(152.f, P.TextWidth(RoleName(Role), 42, EFont::Bold));
	P.Line({ V2(NameEnd + 59, 211), V2(NameEnd + 14, 276) }, Fade(Cyan, 0.55f), 1.3f);
	P.Text(NameEnd + 72, 243, NpcName(Agent), 30, Muted, EFont::Regular, 0.f, 13.f);
	P.Text(483, 314, TEXT("HP"), 30, Muted, EFont::Regular);
	if (Agent.IsAlive())
	{
		HealthCells(P, 546, 303, 408, 22, 6, Percent, 12);
	}
	else
	{
		P.Text(548, 314, TEXT("DOWN"), 30, Red, EFont::Bold, 0.f, 13.f);
	}
}

void SDESpectatorScreen::DrawHologram(FDEHoloPainter& P, const ADEAgent& Agent, float Unit) const
{
	V2 Head;
	const FVector World = Agent.GetActorLocation() + FVector(0, 0, Agent.IsAlive() ? 112 : 20);
	if (!Project(World, Head)) return;

	FVector Eye;
	FRotator Look;
	Controller->GetPlayerViewPoint(Eye, Look);
	const float K = Unit * FMath::Clamp(620.f / FMath::Max(FVector::Dist(Eye, World), 1.f), 0.34f, 0.8f);
	P.SetView(Head - V2(713, 508) * K, K);

	// Projector cone and ring on the head.
	P.Next();
	P.Fill({ V2(520, 352), V2(897, 352), V2(742, 500), V2(690, 500) },
		{ Hex(0x8C7BFF, 0.10f), Hex(0x8C7BFF, 0.10f), Hex(0x7FC4FF, 0.62f), Hex(0x7FC4FF, 0.62f) });
	P.LineGradient({ V2(520, 356), V2(690, 500) }, Fade(Violet, 0.25f), Cyan, 1.5f, 5.f);
	P.LineGradient({ V2(897, 356), V2(742, 500) }, Fade(Violet, 0.25f), Cyan, 1.5f, 5.f);
	P.Ellipse(V2(713, 505), V2(24, 8), White, 2.5f, 12.f);
	P.Ellipse(V2(715, 512), V2(32, 11), Fade(Cyan, 0.8f), 1.5f, 6.f);

	// Back plate, then the front glass.
	P.Next();
	P.Fill({ V2(400, 352), V2(1305, 352), V2(1283, 380), V2(893, 380) }, Hex(0x232B5C, 0.25f));
	P.LineGradient({ V2(893, 380), V2(1283, 380), V2(1306, 352) }, Fade(Cyan, 0.15f), Fade(Cyan, 0.9f), 1.6f, 6.f);
	P.Next();
	const TArray<V2> Front = { V2(515, 198), V2(1453, 201), V2(1335, 351), V2(383, 354) };
	P.Fill(Front, { Hex(0x26365F, 0.80f), Hex(0x2A2F63, 0.80f), Hex(0x41357F, 0.84f), Hex(0x22305A, 0.80f) });
	const TArray<V2> Side = { V2(1052, 233), V2(1428, 233), V2(1337, 349), V2(972, 349) };
	P.Fill(Side, { Hex(0x35407A, 0.2f), Hex(0x4A3B8E, 0.3f), Hex(0x6A46C0, 0.55f), Hex(0x4A3C94, 0.5f) });
	P.Next();
	P.LineGradient({ V2(449, 277), V2(1020, 277) }, Fade(Cyan, 0.65f), Fade(Cyan, 0.45f), 1.3f);
	P.LineGradient({ V2(972, 349), V2(1052, 233), V2(1428, 233) }, Violet, Fade(Cyan, 0.5f), 1.4f, 3.f);
	P.LineGradient({ V2(383, 354), V2(515, 198), V2(1453, 201) }, Hex(0xC9B8FF), Hex(0x6FC3FF), 2.4f, 12.f);
	P.LineGradient({ V2(383, 354), V2(1335, 351), V2(1453, 201) }, Hex(0x8FB6FF), Hex(0xB68CFF), 2.8f, 14.f);
	for (const V2& Corner : { V2(383, 354), V2(1453, 201) })
	{
		P.LineGradient({ Corner, Corner - V2(22, 0) }, White, Fade(White, 0.f), 1.6f, 6.f);
		P.LineGradient({ Corner, Corner + V2(22, 0) }, White, Fade(White, 0.f), 1.6f, 6.f);
	}

	P.Next();
	DrawIdentity(P, Agent);
	P.Crosshair(V2(1075, 289), 26, Hex(0xC8D2E8));
	P.Text(1114, 290, TEXT("Objective"), 31, White, EFont::Medium, 0.f, 13.f);
	const TArray<V2> Badge = { V2(1276, 262), V2(1346, 262), V2(1332, 320), V2(1262, 320) };
	P.Fill(Badge, { Hex(0x7E57D8), Hex(0x9468E6), Hex(0x7449CB), Hex(0x6440B4) });
	P.Outline(Badge, Hex(0xC4A6FF), 2.f, 8.f);
	const ADECapturePoint* Target = Objective(Agent);
	P.Next();
	P.Text(1303, 291, Target ? FString::Chr(Target->GetLetter()) : TEXT("-"), 42, White, EFont::Bold, 0.5f, 10.f);
}

void SDESpectatorScreen::DrawSelectedPanel(FDEHoloPainter& P, const ADEAgent& Agent) const
{
	const int32 TeamID = Agent.GetTeamID_Implementation();
	P.Next();
	// Second pane behind, like the projected hologram.
	P.LineGradient({ V2(860, 1040), V2(1430, 1040), V2(1462, 1002) }, Fade(Cyan, 0.1f), Fade(Cyan, 0.8f), 1.5f, 6.f);
	P.Next();
	const TArray<V2> Front = { V2(470, 838), V2(1560, 838), V2(1424, 1026), V2(334, 1026) };
	P.Fill(Front, { Hex(0x24345D, 0.88f), Hex(0x2A2F63, 0.88f), Hex(0x43367F, 0.90f), Hex(0x202D55, 0.88f) });
	P.LineGradient({ Front[3], Front[0], Front[1] }, Hex(0xC9B8FF), Hex(0x6FC3FF), 2.2f, 11.f);
	P.LineGradient({ Front[3], Front[2], Front[1] }, Hex(0x8FB6FF), Hex(0xB68CFF), 2.4f, 12.f);

	P.Next();
	P.Image(Portraits[RoleOf(Agent) * 2 + TeamID], 446, 850, 164, 164, false, Fade(White, Agent.IsAlive() ? 1.f : 0.4f));
	P.Line({ V2(630, 936), V2(938, 936) }, Fade(Cyan, 0.45f), 1.2f);

	const FString Name = RoleName(RoleOf(Agent));
	P.RoleGlyph(RoleOf(Agent), V2(648, 870), 21, Muted, 0.35f);
	P.Text(676, 868, Name, 29, White, EFont::Bold, 0.f, 13.f);
	P.Text(676 + P.TextWidth(Name, 29, EFont::Bold) + 22, 870, NpcName(Agent), 20, Muted, EFont::Regular, 0.f, 13.f);
	P.Text(630, 912, TEXT("HP"), 19, Muted, EFont::Regular);
	if (Agent.IsAlive())
	{
		HealthCells(P, 664, 905, 210, 14, 6, Health(Agent), 8);
		P.Text(932, 912, FString::Printf(TEXT("%d%%"), FMath::CeilToInt(Health(Agent) * 100)), 17, White, EFont::Mono, 1.f);
	}
	else
	{
		P.Text(664, 912, TEXT("DOWN"), 19, Red, EFont::Bold, 0.f, 10.f);
	}

	const ADECapturePoint* Target = Objective(Agent);
	P.Crosshair(V2(644, 964), 16, Hex(0xC8D2E8));
	P.Text(670, 965, TEXT("Objective"), 21, White, EFont::Medium, 0.f, 13.f);
	const TArray<V2> Badge = FDEHoloPainter::Slant(776, 947, 42, 35, 8);
	P.Fill(Badge, Hex(0x7E57D8));
	P.Outline(Badge, Hex(0xC4A6FF), 1.6f, 6.f);
	if (Target)
	{
		P.Text(836, 965, FString::Printf(TEXT("%s %d%%"), *TeamName(Target->GetOwnership()),
			FMath::RoundToInt(Target->GetCaptureProgress() * 100)), 15, TeamText(Target->GetOwnership()), EFont::Medium);
	}
	P.Text(630, 1003, TeamName(TeamID) + TEXT(" TEAM"), 15, TeamText(TeamID), EFont::Bold);
	P.Text(738, 1003, TEXT("CLICK FOR THIRD PERSON"), 13, Teal, EFont::Medium);
	P.Next();
	P.Text(801, 965, Target ? FString::Chr(Target->GetLetter()) : TEXT("-"), 25, White, EFont::Bold, 0.5f, 10.f);
	AddRegion(P, 440, 842, 520, 180, EDEScreenAction::ViewAgent, DECourts::NumberOf(&Agent) - 1);

	// Weights, on their own violet pane.
	P.Next();
	const TArray<V2> Pane = { V2(1010, 850), V2(1536, 850), V2(1418, 1015), V2(962, 1015) };
	P.Fill(Pane, { Hex(0x35407A, 0.25f), Hex(0x4A3B8E, 0.3f), Hex(0x6A46C0, 0.42f), Hex(0x4A3C94, 0.4f) });
	P.LineGradient({ Pane[3], Pane[0], Pane[1] }, Violet, Fade(Cyan, 0.5f), 1.3f, 3.f);
	const TArray<float> Weights = Agent.GetEQSWeights().ToArray();
	for (int32 i = 0; i < Weights.Num(); ++i)
	{
		const float Y = 866 + i * 22.2f;
		const float Shift = -i * 8.f;
		P.Next();
		P.Text(1026 + Shift, Y, WeightNames[i], 15, White, EFont::Regular);
		P.Weight(1176 + Shift, Y, 236, 7, Weights[i], Teal, Agent.IsAlive());
		P.Line({ V2(1294 + Shift, Y - 8), V2(1294 + Shift, Y + 8) }, Fade(White, 0.8f), 1.2f);
		P.Text(1474 + Shift, Y, Agent.IsAlive() ? Signed(Weights[i]) : TEXT("--"), 15, Teal, EFont::Mono, 1.f);
	}
}

void SDESpectatorScreen::DrawStatus(FDEHoloPainter& P, const ADEAgent& Agent) const
{
	const int32 TeamID = Agent.GetTeamID_Implementation();
	const int32 Role = RoleOf(Agent);
	const float Percent = Health(Agent);
	P.Next();
	Glass(P, { V2(24, 890), V2(520, 890), V2(478, 1056), V2(24, 1056) }, 0.84f, Team(TeamID));
	P.Fill(FDEHoloPainter::Rect(24, 890, 5, 166), Team(TeamID));
	const TArray<V2> Frame = FDEHoloPainter::Rect(40, 903, 140, 140);
	P.Fill(Frame, { Hex(0x1C2A4C), Hex(0x1C2A4C), Fade(Team(TeamID), 0.55f), Fade(Team(TeamID), 0.55f) });
	P.Next();
	P.Image(Portraits[Role * 2 + TeamID], 40, 903, 140, 140, false, Fade(White, Agent.IsAlive() ? 1.f : 0.4f));
	P.Next();
	P.Outline(Frame, Fade(Cyan, 0.8f), 1.4f, 4.f);
	P.RoleGlyph(Role, V2(209, 920), 18, Muted, 0.35f);
	P.Text(234, 919, RoleName(Role), 28, White, EFont::Bold, 0.f, 13.f);
	P.Text(490, 919, NpcName(Agent), 18, Muted, EFont::Mono, 1.f);

	P.Text(198, 958, TEXT("HP"), 18, Muted, EFont::Medium);
	if (Agent.IsAlive())
	{
		HealthCells(P, 232, 949, 196, 18, 6, Percent, 9);
		P.Text(480, 958, FString::Printf(TEXT("%d"), FMath::CeilToInt(Agent.GetCurrentHealth())), 22, White, EFont::Bold, 1.f);
	}
	else
	{
		P.Text(234, 958, TEXT("DOWN  -  RESPAWNING"), 18, Red, EFont::Bold);
	}

	auto Thin = [&](float Y, const TCHAR* Label, float Value, const FString& Text, const FLinearColor& Color)
	{
		P.Text(198, Y, Label, 13, Muted, EFont::Medium);
		P.Bar(246, Y, 178, 5, Hex(0x33476B));
		P.Text(472, Y, Text, 13, White, EFont::Mono, 1.f);
		P.Next();
		P.Bar(246, Y, 178 * FMath::Clamp(Value, 0.f, 1.f), 5, Color);
	};
	if (const UDEGA_Attack* Attack = Agent.GetAttackAbility())
	{
		Thin(986, TEXT("AMMO"), Attack->GetAmmoPercentage(), FString::FromInt(Attack->GetCurrentAmmo()), Gold);
	}
	Thin(1006, TEXT("MANA"), Agent.GetManaPercentage(), FString::Printf(TEXT("%d%%"), FMath::RoundToInt(Agent.GetManaPercentage() * 100)), Blue);

	const ADECapturePoint* Target = Objective(Agent);
	P.Crosshair(V2(207, 1034), 11, Hex(0xC8D2E8));
	P.Text(226, 1034, TEXT("Objective"), 16, White, EFont::Medium, 0.f, 10.f);
	if (Target)
	{
		P.Next();
		PointChip(P, 308, 1022, 26, 24, Target->GetLetter(), Target->GetOwnership(), 16);
		P.Text(344, 1034, FString::Printf(TEXT("%s %d%%"), *TeamName(Target->GetOwnership()),
			FMath::RoundToInt(Target->GetCaptureProgress() * 100)), 14, TeamText(Target->GetOwnership()), EFont::Medium);
	}
}

void SDESpectatorScreen::DrawWeights(FDEHoloPainter& P, const ADEAgent& Agent) const
{
	P.Next();
	Glass(P, { V2(1424, 772), V2(1896, 772), V2(1896, 1056), V2(1366, 1056) }, 0.84f);
	P.Text(1444, 796, TEXT("EQS WEIGHTS"), 18, White, EFont::Bold, 0.f, 10.f);
	const EDEWeightSource Source = Agent.bIsScriptedAI ? EDEWeightSource::Other : DECourts::SourceOf(Agent.GetMatchManager());
	P.Text(1880, 796, Agent.bIsScriptedAI ? TEXT("SCRIPTED") : Source == EDEWeightSource::HandSet ? TEXT("HAND-SET")
		: Source == EDEWeightSource::None ? TEXT("NO POLICY") : TEXT("DYNAMIC"), 14, Teal, EFont::Mono, 1.f);
	P.LineGradient({ V2(1420, 814), V2(1896, 814) }, Fade(Cyan, 0.6f), Fade(Violet, 0.6f), 1.2f);

	const TArray<float> Weights = Agent.GetEQSWeights().ToArray();
	for (int32 i = 0; i < Weights.Num(); ++i)
	{
		const float Y = 840 + i * 32.f;
		P.Next();
		P.Text(1590, Y, WeightNames[i], 16, White, EFont::Regular, 1.f);
		P.Weight(1604, Y, 216, 8, Weights[i], Teal, Agent.IsAlive());
		P.Line({ V2(1712, Y - 11), V2(1712, Y + 11) }, Fade(White, 0.8f), 1.2f);
		P.Text(1884, Y, Agent.IsAlive() ? Signed(Weights[i]) : TEXT("--"), 16, Teal, EFont::Mono, 1.f);
	}
}

// ---------------------------------------------------------------------------
// Team comparison
// ---------------------------------------------------------------------------

void SDESpectatorScreen::DrawCompare(FDEHoloPainter& P, const FVector2f& Size) const
{
	UDECompareView* View = Controller->GetCompareView();
	// Coordinates below are those of the 1663 x 945 artwork.
	const float Unit = FMath::Min(Size.X / 1663.f, Size.Y / 945.f);
	P.SetView((Size - V2(1663, 945) * Unit) * 0.5f, Unit);
	View->SetFeedSize(FIntPoint(FMath::RoundToInt(809 * Unit * PixelScale), FMath::RoundToInt(449 * Unit * PixelScale)));

	// Backdrop, past the canvas edges for other aspect ratios.
	P.Fill(FDEHoloPainter::Rect(-900, -600, 3463, 2145), Hex(0x0B1424));
	P.Next();
	P.Fill(FDEHoloPainter::Rect(-900, 540, 1700, 405), { Hex(0x0B1424), Hex(0x0B1424, 0.f), Hex(0x3A2468, 0.f), Hex(0x3A2468, 0.75f) });
	P.Fill(FDEHoloPainter::Rect(860, 540, 1700, 405), { Hex(0x0B1424, 0.f), Hex(0x0B1424), Hex(0x0F4152, 0.55f), Hex(0x0F4152, 0.f) });
	for (int32 i = 0; i < 9; ++i)
	{
		P.Line({ V2(0, 640 + i * 16), V2(38, 640 + i * 16) }, Hex(0x2B4368, 0.35f), 1.f);
	}

	// Header frame.
	P.Next();
	P.Fill({ V2(22, 14), V2(776, 14), V2(737, 80), V2(22, 80) }, { Hex(0x14213A), Hex(0x101B30), Hex(0x101B30), Hex(0x131F38) });
	P.Fill({ V2(998, 14), V2(1647, 14), V2(1647, 80), V2(955, 80) }, { Hex(0x102A3A), Hex(0x14213A), Hex(0x171E3A), Hex(0x0F2838) });
	P.Outline(FDEHoloPainter::Rect(22, 14, 1625, 66), Hex(0x37547E), 1.2f);
	P.Line({ V2(776, 14), V2(737, 80) }, Hex(0x6FB6F2), 2.f, 7.f);
	P.Line({ V2(764, 34), V2(745, 66) }, Hex(0x9BD4FF), 3.f, 6.f);
	P.LineGradient({ V2(1646, 14), V2(998, 14), V2(955, 80), V2(1646, 80) }, Fade(Hex(0x3E7FA6), 0.7f), Hex(0x58D6E6), 1.6f, 6.f);
	P.Next();
	P.Fill({ V2(20, 14), V2(48, 14), V2(20, 40) }, Hex(0x9A5BF0));
	P.Fill({ V2(1602, 75), V2(1648, 75), V2(1648, 82), V2(1597, 82) }, Hex(0x9A5BF0));

	const FString Map = Controller->GetWorld()->GetMapName();
	FString Arena, Format;
	const FString Clean = Map.RightChop(Controller->GetWorld()->StreamingLevelsPrefix.Len());
	if (!Clean.Split(TEXT("_"), &Arena, &Format)) Arena = Clean;
	P.Text(799, 27, Arena.ToUpper(), 15, White, EFont::Regular);
	P.Text(924, 27, Format, 15, White, EFont::Regular, 1.f);
	const float Clock = DECourts::ClockOf(View->GetSide(0).Court.Get());
	P.Text(859.5f, 62, FString::Printf(TEXT("%02d:%04.1f"), FMath::FloorToInt(Clock / 60),
		FMath::FloorToFloat(FMath::Fmod(Clock, 60.f) * 10) / 10), 32, White, EFont::Mono, 0.5f);

	// Panel glass, one piece under both halves.
	P.Next();
	P.Fill({ V2(40, 566), V2(1618, 566), V2(1634, 584), V2(1634, 900), V2(1618, 917), V2(54, 917), V2(40, 903) },
		{ Hex(0x1A2A48, 0.75f), Hex(0x1A2A48, 0.6f), Hex(0x1A2A48, 0.6f), Hex(0x0F2A40, 0.8f), Hex(0x0F2A40, 0.8f), Hex(0x2B2256, 0.85f), Hex(0x2B2256, 0.85f) });
	P.Next();
	P.Fill({ V2(40, 566), V2(865, 566), V2(865, 635), V2(40, 635) }, { Hex(0x263B63), Hex(0x1A2947, 0.7f), Hex(0x18253F, 0.5f), Hex(0x223254) });
	P.Fill({ V2(883, 566), V2(1618, 566), V2(1634, 584), V2(1634, 635), V2(865, 635), V2(865, 588) },
		{ Hex(0x4A3488), Hex(0x232A50, 0.6f), Hex(0x232A50, 0.6f), Hex(0x232A50, 0.4f), Hex(0x4B3690), Hex(0x4B3690) });
	P.LineGradient({ V2(40, 903), V2(40, 566), V2(865, 566) }, Hex(0x7A5BD0), Hex(0x4C7FBC), 1.7f, 5.f);
	P.LineGradient({ V2(40, 903), V2(54, 917), V2(1618, 917), V2(1634, 900), V2(1634, 635) }, Hex(0x9A5BF0), Hex(0x5C6FD0), 1.7f, 6.f);
	P.LineGradient({ V2(40, 635), V2(865, 635) }, Hex(0x7FB2F0), Hex(0x4C6FA8), 1.4f, 4.f);
	P.LineGradient({ V2(1634, 635), V2(865, 635), V2(865, 588), V2(883, 566), V2(1618, 566), V2(1634, 584), V2(1634, 635) },
		Hex(0x9A7BF0), Hex(0x7B6BE0), 1.7f, 6.f);
	P.Next();
	P.LineGradient({ V2(52, 917), V2(128, 917) }, Hex(0xB07BFF), Hex(0xB07BFF, 0.f), 3.f, 8.f);
	P.LineGradient({ V2(1250, 914), V2(1620, 914) }, Hex(0x5CB8FF, 0.1f), Hex(0x7CD0FF), 2.6f, 8.f);
	P.Fill({ V2(1636, 912), V2(1636, 922), V2(1626, 922) }, Hex(0x9A5BF0));

	const TArray<FString> Badges = { TEXT("-"), TEXT("H"), TEXT("D"), TEXT("P") };
	const TArray<FString> Names = { TEXT("No policy"), TEXT("Hand-set"), TEXT("Dynamic"), TEXT("Policy") };
	for (int32 Side = 0; Side < 2; ++Side)
	{
		const FDECompareSide& S = View->GetSide(Side);
		const ADEMatchManager* Court = S.Court.Get();
		const ADEAgent* Agent = View->GetAgent(Side);
		const FLinearColor Tint = Side ? Teal : Gold;
		const FLinearColor Title = Side ? Teal : White;
		const int32 Kind = static_cast<int32>(S.Source);

		// Header: badge, name, score.
		P.Next();
		const float BadgeX = Side ? 1022 : 59;
		const TArray<V2> Badge = FDEHoloPainter::Rect(BadgeX, 24, 46, 44);
		P.Fill(Badge, Side ? Hex(0x12404C) : Hex(0x182540));
		P.Outline(Badge, Side ? Hex(0x3FA9B4) : Hex(0x405575), 1.3f, Side ? 4.f : 0.f);
		P.Text(BadgeX + 23, 46, Badges[Kind], 27, Title, EFont::Regular, 0.5f);
		P.Text(Side ? 1093 : 127, 45, Names[Kind], 26, Title, EFont::Regular);
		const float ScoreX = Side ? 926 : 0;
		P.Text(428 + ScoreX, 45, TEXT("BLUE"), 22, Blue, EFont::Mono);
		P.Text(536 + ScoreX, 45, FString::Printf(TEXT("%03d"), Court ? Court->GetFinalTeamScore(1) : 0), 22, Blue, EFont::Mono, 1.f);
		P.Text(591 + ScoreX + Side * 5, 45, TEXT("RED"), 22, Red, EFont::Mono);
		P.Text(688 + ScoreX + Side * 4, 45, FString::Printf(TEXT("%03d"), Court ? Court->GetFinalTeamScore(0) : 0), 22, Red, EFont::Mono, 1.f);

		// Live feed with corner marks.
		const float FeedX = Side ? 838 : 18;
		if (S.Feed)
		{
			P.Image(S.Brush, FeedX, 97, 809, 449, true);
		}
		P.Next();
		P.Outline(FDEHoloPainter::Rect(FeedX, 97, 809, 449), Hex(0x4F86BC), 1.4f, 3.f);
		for (int32 Corner = 0; Corner < 4; ++Corner)
		{
			const float Sx = Corner & 1 ? -1.f : 1.f;
			const float Sy = Corner & 2 ? -1.f : 1.f;
			const V2 At(Corner & 1 ? FeedX + 797 : FeedX + 12, Corner & 2 ? 535 : 107);
			P.Line({ At + V2(0, 24 * Sy), At, At + V2(24 * Sx, 0) }, Fade(White, 0.85f), 1.8f);
		}

		// Agent strip: role, health, points.
		const float X = Side ? 916 : 69;
		const float Y = Side ? 597 : 596;
		const FString Role = RoleName(static_cast<int32>(View->GetRole()));
		const bool bAlive = Agent && Agent->IsAlive();
		P.Next();
		P.Text(X, Y, Role, Role.Len() > 7 ? 22 : 27, White, EFont::Medium);
		const float Slash = X + FMath::Max(116.f, P.TextWidth(Role, Role.Len() > 7 ? 22 : 27, EFont::Medium) + 12.f);
		P.Line({ V2(Slash, 616), V2(Slash + 8, 594) }, Violet, 3.5f, 6.f);
		const float HpX = Side ? 1078 : 244;
		P.Text(HpX, 605, bAlive ? FString::Printf(TEXT("HP %d%%"), FMath::CeilToInt(Health(*Agent) * 100)) : TEXT("DOWN"),
			18, bAlive ? Hex(0xC4CEE2) : Red, EFont::Regular);
		const float BarX = Side ? 1168 : 331;
		const float BarW = Side ? 157 : 178;
		P.Bar(BarX, 605, BarW, 10, Hex(0x33415F));
		P.Next();
		if (bAlive) P.Bar(BarX, 605, BarW * FMath::Max(Health(*Agent), 0.06f), 10, Hex(0xA06CF5));
		AddRegion(P, X - 10, 572, 150, 58, EDEScreenAction::CompareRole);

		const float ChipX = Side ? 1366 : 550;
		const float ChipPitch = Side ? 48.5f : 51.5f;
		for (int32 i = 0; Court && i < Court->GetCapturePoints().Num(); ++i)
		{
			const ADECapturePoint* Point = Court->GetCapturePoints()[i];
			if (!IsValid(Point)) continue;
			PointChip(P, ChipX + i * ChipPitch, 582, 43, 39, Point->GetLetter(), Point->GetOwnership(), 20, View->GetPoint() == i);
			AddRegion(P, ChipX + i * ChipPitch, 582, 43, 39, EDEScreenAction::ComparePoint, i);
		}

		// Weights on [-1, 1] tracks.
		const TArray<float> Weights = Agent ? Agent->GetEQSWeights().ToArray() : TArray<float>();
		const float TrackX = Side ? 1000 : 207;
		for (int32 i = 0; i < Weights.Num(); ++i)
		{
			const float RowY = 676 + i * 33.4f;
			P.Next();
			P.Weight(TrackX, RowY, 465, 9, Weights[i], Tint, bAlive);
			P.Text(Side ? 1561 : 168, RowY, bAlive ? Signed(Weights[i]) : TEXT("--"), 20,
				Side ? Hex(0xA9F3EE) : Hex(0xF3D9A8), EFont::Mono, 1.f);
		}
		P.Next();
		P.Line({ V2(TrackX + 232.5f, 664), V2(TrackX + 232.5f, 893) }, Hex(0xB9CDEB), 1.4f);
	}

	P.Next();
	for (int32 i = 0; i < 7; ++i)
	{
		const float RowY = 673 + i * 33.9f;
		P.Text(836, RowY, WeightNames[i], 20, White, EFont::Regular, 0.5f);
		if (i < 6) P.LineGradient({ V2(700, RowY + 17), V2(836, RowY + 17), V2(968, RowY + 17) }, Hex(0x40608C, 0.15f), Hex(0x40608C, 0.75f), 1.f);
	}
	if (!DEDemo::IsEnabled()) P.Text(836, 934, TEXT("TAB / ESC  close"), 12, Fade(Muted, 0.75f), EFont::Regular, 0.5f);
}

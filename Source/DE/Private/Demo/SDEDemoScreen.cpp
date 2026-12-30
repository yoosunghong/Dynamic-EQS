// Copyright Epic Games, Inc. All Rights Reserved.

#include "SDEDemoScreen.h"
#include "DEDemoDirector.h"
#include "DEDemoSound.h"
#include "DEGridView.h"
#include "../Player/DECompareView.h"
#include "../UI/DEHoloPainter.h"
#include "Actors/DECapturePoint.h"
#include "Characters/DEAgent.h"
#include "Engine/GameViewportClient.h"
#include "Framework/Application/SlateApplication.h"
#include "Engine/SceneCapture2D.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Player/DESpectatorController.h"
#include "Team/DEMatchManager.h"
#include "Widgets/SViewport.h"

using namespace DEHolo;
using EFont = FDEHoloPainter::EFont;
using V2 = FVector2f;

namespace
{
	// The left weight tracks of SDESpectatorScreen::DrawCompare, in its 1663 x 945 space.
	constexpr float WeightTrackX = 207, TrackY = 676, TrackW = 465, TrackPitch = 33.4f;

	FString Clock(const ADEMatchManager* Court)
	{
		const int32 Seconds = FMath::FloorToInt(DECourts::ClockOf(Court));
		return FString::Printf(TEXT("%02d:%02d"), Seconds / 60, Seconds % 60);
	}

	/** Candidate positions as dots, best last with a ring. Project maps world to design space. */
	void DrawCandidates(FDEHoloPainter& P, const FDEDemoCandidates& C, float Size, TFunctionRef<bool(const FVector&, V2&)> Project)
	{
		if (!C.Agent.IsValid()) return;
		int32 Best = INDEX_NONE;
		P.Next();
		for (int32 i = 0; i < C.Places.Num(); ++i)
		{
			if (Best == INDEX_NONE || C.Scores[i] > C.Scores[Best]) Best = i;
			V2 At;
			if (!Project(C.Places[i], At)) continue;
			const float Score = C.Scores[i];
			const FLinearColor Color = Score < 0.5f ? FMath::Lerp(Violet, Cyan, Score * 2.f) : FMath::Lerp(Cyan, Gold, Score * 2.f - 1.f);
			const float R = Size * (0.55f + 0.6f * Score);
			P.Fill({ At + V2(-R, 0), At + V2(0, -R * 0.6f), At + V2(R, 0), At + V2(0, R * 0.6f) }, Fade(Color, 0.3f + 0.65f * Score));
		}
		V2 At;
		if (Best != INDEX_NONE && Project(C.Places[Best], At))
		{
			P.Next();
			P.Ellipse(At, V2(Size * 2.6f, Size * 1.6f), White, 2.f, 6.f);
		}
	}
}

void SDEDemoScreen::Construct(const FArguments& InArgs)
{
	Director = InArgs._Director;
	Controller = InArgs._Controller;
	SetCanTick(false);
}

const TCHAR* SDEDemoScreen::T(const TCHAR* Korean, const TCHAR* English) const
{
	return Director->IsKorean() ? Korean : English;
}

// ---------------------------------------------------------------------------
// Input
// ---------------------------------------------------------------------------

const SDEDemoScreen::FRegion* SDEDemoScreen::Find(const V2& Local) const
{
	for (int32 i = Regions.Num() - 1; i >= 0; --i)
	{
		if (Regions[i].Box.IsInside(Local)) return &Regions[i];
	}
	return nullptr;
}

bool SDEDemoScreen::Locate(EAction Action, int32 Value, const V2& Along, V2& OutAbsolute) const
{
	const FRegion* Region = Regions.FindByPredicate([=](const FRegion& R) { return R.Action == Action && R.Value == Value; });
	if (!Region) return false;
	OutAbsolute = V2(GetTickSpaceGeometry().LocalToAbsolute(Region->Box.Min + Region->Box.GetSize() * Along));
	return true;
}

FReply SDEDemoScreen::OnMouseButtonDown(const FGeometry& Geometry, const FPointerEvent& Event)
{
	if (Event.GetEffectingButton() != EKeys::LeftMouseButton || !Director.IsValid() || !Controller.IsValid()) return FReply::Unhandled();

	const V2 Local(Geometry.AbsoluteToLocal(Event.GetScreenSpacePosition()));
	if (const FRegion* Hit = Find(Local))
	{
		if (Hit->Action == EAction::Slider)
		{
			Dragged = Hit->Value;
			Drag(Local);
			return FReply::Handled().CaptureMouse(SharedThis(this));
		}
		Do(Hit->Action, Hit->Value);
	}
	else if (Director->GetMode() == EDEDemoMode::Watch || Director->GetMode() == EDEDemoMode::Compare)
	{
		Controller->ClickAt(FVector2D(Local) * Geometry.Scale);
	}
	const TSharedPtr<SViewport> Viewport = Controller->GetWorld()->GetGameViewport()->GetGameViewportWidget();
	return Viewport ? FReply::Handled().SetUserFocus(Viewport.ToSharedRef(), EFocusCause::Mouse) : FReply::Handled();
}

FReply SDEDemoScreen::OnMouseMove(const FGeometry& Geometry, const FPointerEvent& Event)
{
	if (Dragged == INDEX_NONE || !HasMouseCapture())
	{
		const FRegion* Hit = Find(V2(Geometry.AbsoluteToLocal(Event.GetScreenSpacePosition())));
		const EAction Action = Hit ? Hit->Action : EAction::None;
		const int32 Value = Hit ? Hit->Value : 0;
		if (Action != HoverAction || Value != HoverValue)
		{
			HoverAction = Action;
			HoverValue = Value;
			if (Action != EAction::None && Director.IsValid()) Director->PlaySound(EDESound::Hover);
		}
		return FReply::Unhandled();
	}
	Drag(V2(Geometry.AbsoluteToLocal(Event.GetScreenSpacePosition())));
	return FReply::Handled();
}

FReply SDEDemoScreen::OnMouseButtonUp(const FGeometry& Geometry, const FPointerEvent& Event)
{
	if (Dragged == INDEX_NONE || Event.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	Dragged = INDEX_NONE;
	const TSharedPtr<SViewport> Viewport = Controller.IsValid() ? Controller->GetWorld()->GetGameViewport()->GetGameViewportWidget() : nullptr;
	FReply Reply = FReply::Handled().ReleaseMouseCapture();
	return Viewport ? Reply.SetUserFocus(Viewport.ToSharedRef(), EFocusCause::Mouse) : Reply;
}

void SDEDemoScreen::Drag(const V2& Local)
{
	const FRegion* Track = Regions.FindByPredicate([this](const FRegion& R) { return R.Action == EAction::Slider && R.Value == Dragged; });
	if (!Track || !Director.IsValid()) return;
	// The region reaches past the track on both sides, so that the ends are easy to hit.
	const float Unit = (Track->Box.Max.X - Track->Box.Min.X) / (TrackW + 20.f);
	const float Along = ((Local.X - Track->Box.Min.X) / Unit - 10.f) / TrackW;
	const float Value = FMath::RoundToFloat((Along * 2.f - 1.f) * 20.f) / 20.f;
	Director->SetFixedWeight(static_cast<int32>(Controller->GetCompareView()->GetRole()), Dragged, Value);
}

bool SDEDemoScreen::Do(EAction Action, int32 Value)
{
	switch (Action)
	{
	case EAction::Mode:       Director->SetMode(static_cast<EDEDemoMode>(Value)); return true;
	case EAction::Quit:       UKismetSystemLibrary::QuitGame(Controller.Get(), nullptr, EQuitPreference::Quit, false); return true;
	case EAction::Restart:    Director->Restart(); return true;
	case EAction::Pause:      Director->TogglePause(); return true;
	case EAction::Speed:      Director->CycleSpeed(); return true;
	case EAction::Tier:       Director->CycleTier(); return true;
	case EAction::Quality:    Director->CycleQuality(); return true;
	case EAction::Language:   Director->ToggleLanguage(); return true;
	case EAction::Weights:    Director->CycleFixedWeights(); return true;
	case EAction::Candidates: Director->ToggleCandidates(); return true;
	case EAction::Pair:       Director->ShowPair(Value); return true;
	case EAction::Sound:      Director->ToggleSound(); return true;
	default:                  return false;
	}
}

// ---------------------------------------------------------------------------
// Parts
// ---------------------------------------------------------------------------

bool SDEDemoScreen::Hovered(const FDEHoloPainter& P, float X, float Y, float W, float H) const
{
	return FBox2f(P.ToLocal(V2(X, Y)), P.ToLocal(V2(X + W, Y + H))).IsInside(Cursor);
}

void SDEDemoScreen::Region(const FDEHoloPainter& P, float X, float Y, float W, float H, EAction Action, int32 Value) const
{
	Regions.Add({ FBox2f(P.ToLocal(V2(X, Y)), P.ToLocal(V2(X + W, Y + H))), Action, Value });
}

void SDEDemoScreen::Button(FDEHoloPainter& P, float X, float Y, float W, float H, const FString& Label, const TCHAR* Key,
	EAction Action, int32 Value, bool bOn) const
{
	const bool bHover = Hovered(P, X, Y, W, H);
	const TArray<V2> Box = FDEHoloPainter::Rect(X, Y, W, H);
	P.Fill(Box, bHover ? Hex(0x2C4478, 0.96f) : bOn ? Hex(0x1D4A5C, 0.92f) : Hex(0x17233F, 0.92f));
	P.Outline(Box, bHover ? White : bOn ? Teal : Fade(Steel, 0.9f), 1.2f, bHover ? 6.f : 0.f);
	const float Pixels = FMath::Min(H * 0.5f, 17.f);
	if (Key)
	{
		P.Text(X + 9, Y + H * 0.5f, Key, Pixels * 0.9f, Teal, EFont::Mono);
		const float Start = X + 14 + P.TextWidth(Key, Pixels * 0.9f, EFont::Mono);
		P.Text((Start + X + W - 5) * 0.5f, Y + H * 0.5f, Label, Pixels, White, EFont::Medium, 0.5f);
	}
	else
	{
		P.Text(X + W * 0.5f, Y + H * 0.5f, Label, Pixels, White, EFont::Medium, 0.5f);
	}
	Region(P, X, Y, W, H, Action, Value);
}

void SDEDemoScreen::Toolbar(FDEHoloPainter& P, float Y, float Height, float Center) const
{
	const float W = Height * 6.2f, Gap = Height * 0.4f;
	const bool bCandidates = Director->GetMode() != EDEDemoMode::Grid;
	const int32 Num = bCandidates ? 5 : 4;
	float X = Center - (W * Num + Gap * (Num - 1)) * 0.5f;
	P.Next();
	Button(P, X, Y, W, Height, T(TEXT("다시 시작"), TEXT("Restart")), TEXT("R"), EAction::Restart);
	X += W + Gap;
	Button(P, X, Y, W, Height, Director->IsPaused() ? T(TEXT("계속"), TEXT("Resume")) : T(TEXT("일시정지"), TEXT("Pause")),
		TEXT("P"), EAction::Pause, 0, Director->IsPaused());
	X += W + Gap;
	Button(P, X, Y, W, Height, FString::Printf(TEXT("%s %d×"), T(TEXT("속도"), TEXT("Speed")), Director->GetSpeed()),
		TEXT("F"), EAction::Speed, 0, Director->GetSpeed() > 1);
	X += W + Gap;
	if (bCandidates)
	{
		Button(P, X, Y, W, Height, T(TEXT("EQS 후보"), TEXT("EQS scores")), TEXT("E"), EAction::Candidates, 0, Director->AreCandidatesShown());
		X += W + Gap;
	}
	Button(P, X, Y, W, Height, T(TEXT("메뉴"), TEXT("Menu")), TEXT("Esc"), EAction::Mode, static_cast<int32>(EDEDemoMode::Menu));
}

void SDEDemoScreen::Page(FDEHoloPainter& P, const V2& Size, float Unit, const TCHAR* Title) const
{
	P.SetView((Size - V2(1920, 1080) * Unit) * 0.5f, Unit);
	P.Fill(FDEHoloPainter::Rect(-2000, -2000, 5920, 5080), Hex(0x070D1A, 0.8f));
	P.Next();
	P.Text(160, 120, Title, 40, White, EFont::Bold);
	P.LineGradient({ V2(160, 160), V2(1760, 160) }, Cyan, Fade(Violet, 0.4f), 2.f, 6.f);
	Button(P, 1580, 96, 180, 44, T(TEXT("메뉴로"), TEXT("Menu")), TEXT("Esc"), EAction::Mode, static_cast<int32>(EDEDemoMode::Menu));
}

int32 SDEDemoScreen::OnPaint(const FPaintArgs& Args, const FGeometry& Geometry, const FSlateRect& Culling,
	FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bEnabled) const
{
	Regions.Reset();
	const V2 Size(Geometry.GetLocalSize());
	if (!Director.IsValid() || !Controller.IsValid() || Size.X < 1.f || Size.Y < 1.f) return Layer;
	PixelScale = Geometry.Scale;
	Cursor = V2(Geometry.AbsoluteToLocal(FSlateApplication::Get().GetCursorPos()));

	FDEHoloPainter P(Out, Geometry, Layer);
	const float Unit = FMath::Min(Size.X / 1920.f, Size.Y / 1080.f);
	switch (Director->GetMode())
	{
	case EDEDemoMode::Menu:    DrawMenu(P, Size, Unit); break;
	case EDEDemoMode::Compare: DrawCompare(P, Size); break;
	case EDEDemoMode::Grid:    DrawGrid(P, Size, Unit); break;
	case EDEDemoMode::Watch:   DrawWatch(P, Size, Unit); break;
	case EDEDemoMode::Results: DrawResults(P, Size, Unit); break;
	case EDEDemoMode::Help:    DrawHelp(P, Size, Unit); break;
	}
	return P.GetTopLayer();
}

// ---------------------------------------------------------------------------
// Menu
// ---------------------------------------------------------------------------

void SDEDemoScreen::DrawMenu(FDEHoloPainter& P, const V2& Size, float Unit) const
{
	P.SetView(V2(0, (Size.Y - 1080 * Unit) * 0.5f), Unit);
	P.Fill(FDEHoloPainter::Rect(-100, -2000, 1300, 5080), { Hex(0x070D1A, 0.94f), Hex(0x070D1A, 0.f), Hex(0x070D1A, 0.f), Hex(0x070D1A, 0.94f) });
	P.Next();
	P.Text(120, 150, TEXT("DYNAMIC EQS"), 68, White, EFont::Bold);
	P.LineGradient({ V2(122, 202), V2(760, 202) }, Cyan, Fade(Violet, 0.f), 2.5f, 8.f);
	P.Text(122, 236, T(TEXT("5대5 거점전 AI: 이동 판단(EQS)의 가중치를 사람이 고정했을 때와"),
		TEXT("5v5 capture AI: movement scoring (EQS) with weights fixed by hand")), 21, Muted, EFont::Regular);
	P.Text(122, 266, T(TEXT("학습된 정책이 실시간으로 바꿀 때를 비교합니다."),
		TEXT("compared with weights changed live by a learned policy.")), 21, Muted, EFont::Regular);

	struct FItem { EDEDemoMode Mode; const TCHAR* Title; const TCHAR* Text; };
	const FItem Items[] = {
		{ EDEDemoMode::Compare, T(TEXT("분할 비교"), TEXT("Split comparison")),
			T(TEXT("왼쪽은 수동 고정 가중치, 오른쪽은 학습된 동적 가중치"), TEXT("Fixed weights on the left, the learned policy on the right")) },
		{ EDEDemoMode::Grid, T(TEXT("8개 환경 동시 구동"), TEXT("Eight environments at once")),
			T(TEXT("고정·동적 네 쌍, 경기 8개를 한 화면에서"), TEXT("Four fixed/dynamic pairs, eight matches on one screen")) },
		{ EDEDemoMode::Watch, T(TEXT("자유 관전"), TEXT("Free camera")),
			T(TEXT("경기장을 날아다니며 NPC를 고르고 3인칭으로 따라가기"), TEXT("Fly around, pick an NPC and follow it in third person")) },
		{ EDEDemoMode::Results, T(TEXT("실험 결과"), TEXT("Experiment results")),
			T(TEXT("두 번의 대조 실험과 해석의 한계"), TEXT("Two controlled experiments and what they do not show")) },
		{ EDEDemoMode::Help, T(TEXT("조작 안내"), TEXT("Controls")), T(TEXT("키와 마우스"), TEXT("Keyboard and mouse")) } };
	float Y = 330;
	for (const FItem& Item : Items)
	{
		const bool bHover = Hovered(P, 120, Y, 700, 88);
		const TArray<V2> Card = { V2(120, Y), V2(820, Y), V2(796, Y + 88), V2(120, Y + 88) };
		P.Next();
		P.Fill(Card, bHover ? Hex(0x2C4478, 0.95f) : Hex(0x17233F, 0.84f));
		P.Outline(Card, bHover ? White : Fade(Steel, 0.9f), 1.4f, bHover ? 9.f : 0.f);
		P.Fill(FDEHoloPainter::Rect(120, Y, 6, 88), bHover ? Teal : Violet);
		P.Text(152, Y + 31, Item.Title, 27, White, EFont::Bold);
		P.Text(152, Y + 63, Item.Text, 17, Muted, EFont::Regular);
		Region(P, 120, Y, 700, 88, EAction::Mode, static_cast<int32>(Item.Mode));
		Y += 102;
	}

	P.Next();
	const TCHAR* Tiers[] = { T(TEXT("쉬움"), TEXT("Easy")), T(TEXT("보통"), TEXT("Normal")), T(TEXT("어려움"), TEXT("Hard")), T(TEXT("전문가"), TEXT("Expert")) };
	const TCHAR* Levels[] = { T(TEXT("낮음"), TEXT("Low")), T(TEXT("보통"), TEXT("Medium")), T(TEXT("높음"), TEXT("High")) };
	Button(P, 120, 866, 206, 42, FString::Printf(TEXT("%s: %s"), T(TEXT("상대 난이도"), TEXT("Opponent")), Tiers[Director->GetTier()]), nullptr, EAction::Tier);
	Button(P, 336, 866, 162, 42, FString::Printf(TEXT("%s: %s"), T(TEXT("그래픽"), TEXT("Graphics")), Levels[Director->GetQuality()]), nullptr, EAction::Quality);
	Button(P, 508, 866, 116, 42, Director->IsSoundOn() ? T(TEXT("소리: 켬"), TEXT("Sound: on")) : T(TEXT("소리: 끔"), TEXT("Sound: off")), nullptr, EAction::Sound);
	Button(P, 634, 866, 86, 42, Director->IsKorean() ? TEXT("English") : TEXT("한국어"), nullptr, EAction::Language);
	Button(P, 730, 866, 76, 42, T(TEXT("종료"), TEXT("Quit")), nullptr, EAction::Quit);
	P.Text(122, 934, T(TEXT("난이도는 다음 경기부터 적용됩니다. 이 데모의 경기 점수는 실험 결과가 아닙니다."),
		TEXT("Difficulty applies from the next match. Scores in this demo are not experiment results.")), 15, Muted, EFont::Regular);
	if (!Director->IsPolicyReady())
	{
		P.Text(122, 962, T(TEXT("학습된 정책을 불러오지 못했습니다. 오른쪽 팀은 움직이지 않습니다."),
			TEXT("The learned policy could not be loaded. Its team will not move.")), 17, Red, EFont::Bold);
	}
}

// ---------------------------------------------------------------------------
// Split comparison
// ---------------------------------------------------------------------------

void SDEDemoScreen::DrawCompare(FDEHoloPainter& P, const V2& Size) const
{
	const UDECompareView* View = Controller->GetCompareView();
	if (!View || !View->IsOpen()) return;
	// Same mapping as SDESpectatorScreen::DrawCompare.
	const float Unit = FMath::Min(Size.X / 1663.f, Size.Y / 945.f);
	P.SetView((Size - V2(1663, 945) * Unit) * 0.5f, Unit);

	const EDEFixedWeights Fixed = Director->GetFixedWeights();
	const TCHAR* Kind = Fixed == EDEFixedWeights::HandSet ? T(TEXT("사람이 정한 값 (실험의 H)"), TEXT("Chosen by hand (arm H)"))
		: Fixed == EDEFixedWeights::Mean ? T(TEXT("정책 출력의 역할별 평균 (실험의 M)"), TEXT("Policy output averaged per role (arm M)"))
		: T(TEXT("직접 바꾼 값"), TEXT("Your own values"));
	for (int32 Side = 0; Side < 2; ++Side)
	{
		const float X = Side ? 838 : 18;
		const FDECompareSide& S = View->GetSide(Side);
		DrawCandidates(P, Director->GetCandidates(Side), 6.f, [&S, X](const FVector& World, V2& Out)
		{
			V2 UV;
			if (!DEProjectToFeed(S.Camera, 809.f / 449.f, World, UV)) return false;
			Out = V2(X + UV.X * 809, 97 + UV.Y * 449);
			return true;
		});

		const FLinearColor Tint = Side ? Teal : Gold;
		const TArray<V2> Plate = { V2(X + 20, 116), V2(X + 392, 116), V2(X + 372, 176), V2(X + 20, 176) };
		P.Next();
		P.Fill(Plate, Side ? Hex(0x0E3440, 0.88f) : Hex(0x3A2C12, 0.88f));
		P.Outline(Plate, Tint, 1.6f, 6.f);
		P.Fill(FDEHoloPainter::Rect(X + 20, 116, 6, 60), Tint);
		P.Text(X + 40, 135, Side ? T(TEXT("학습된 동적 가중치"), TEXT("LEARNED · DYNAMIC")) : T(TEXT("수동 고정 가중치"), TEXT("MANUAL · FIXED")), 23, Tint, EFont::Bold);
		P.Text(X + 40, 161, Side ? T(TEXT("정책이 0.3초마다 7개 값을 새로 정함"), TEXT("The policy sets all seven values every 0.3 s")) : Kind, 13.5f, White, EFont::Regular);

		const float NextIn = Director->GetNextMatchIn(Director->GetPair());
		const ADEMatchManager* Court = S.Court.Get();
		if (Court && Court->HasMatchEnded())
		{
			const int32 Winner = Court->GetFinalWinnerTeamID();
			P.Next();
			const TArray<V2> Box = FDEHoloPainter::Rect(X + 200, 270, 409, 92);
			P.Fill(Box, Hex(0x0B1424, 0.9f));
			P.Outline(Box, Team(Winner), 2.f, 9.f);
			P.Text(X + 404, 302, Winner == 1 ? T(TEXT("BLUE 승리"), TEXT("BLUE WINS")) : Winner == 0 ? T(TEXT("RED 승리"), TEXT("RED WINS")) : T(TEXT("무승부"), TEXT("DRAW")),
				30, TeamText(Winner), EFont::Bold, 0.5f);
			P.Text(X + 404, 338, NextIn >= 0.f ? FString::Printf(TEXT("%s %d%s"), T(TEXT("다음 경기까지"), TEXT("Next match in")), FMath::CeilToInt(NextIn), T(TEXT("초"), TEXT(" s")))
				: FString(T(TEXT("다른 쪽 경기를 기다리는 중"), TEXT("Waiting for the other match"))), 15, White, EFont::Regular, 0.5f);
		}
	}

	P.Next();
	Button(P, 38, 184, 230, 26, Fixed == EDEFixedWeights::HandSet ? T(TEXT("평균 고정값(M)으로 바꾸기"), TEXT("Use the average (M)"))
		: T(TEXT("사람이 정한 값(H)으로 되돌리기"), TEXT("Back to hand-set (H)")), TEXT("G"), EAction::Weights);
	Button(P, 1497, 116, 130, 26, FString::Printf(TEXT("%s %d/4"), T(TEXT("경기 쌍"), TEXT("Pair")), Director->GetPair() + 1), TEXT("N"),
		EAction::Pair, Director->GetPair() + 1);
	if (Director->AreCandidatesShown())
	{
		for (float X : { 18.f, 838.f })
		{
			P.Fill(FDEHoloPainter::Rect(X + 184, 518, 440, 24), Hex(0x070D1A, 0.78f));
			P.Next();
			P.Text(X + 404, 530, T(TEXT("점 = EQS 후보 위치 · 보라 낮은 점수 → 금색 높은 점수 · 고리 = 최고점"),
				TEXT("Dots: EQS candidates, violet low to gold high. Ring: best")), 13, White, EFont::Regular, 0.5f);
		}
	}

	// The left tracks are sliders for the role on screen.
	for (int32 i = 0; i < 7; ++i)
	{
		const float Y = TrackY + i * TrackPitch;
		if (Hovered(P, WeightTrackX - 10, Y - 14, TrackW + 20, 28) || Dragged == i)
		{
			P.Outline(FDEHoloPainter::Rect(WeightTrackX - 8, Y - 13, TrackW + 16, 26), Gold, 1.2f, 4.f);
		}
		Region(P, WeightTrackX - 10, Y - 14, TrackW + 20, 28, EAction::Slider, i);
	}
	P.Text(440, 648, T(TEXT("막대를 끌면 왼쪽 팀의 이 역할 가중치가 바로 바뀝니다"), TEXT("Drag a bar to change this role's weights on the left")), 13, Gold, EFont::Regular, 0.5f);
	Toolbar(P, 921, 21, 831);
}

// ---------------------------------------------------------------------------
// Eight courts
// ---------------------------------------------------------------------------

void SDEDemoScreen::DrawGrid(FDEHoloPainter& P, const V2& Size, float Unit) const
{
	constexpr float W = 456, FeedH = 362, Pitch = 466, Left = 33;
	P.SetView((Size - V2(1920, 1080) * Unit) * 0.5f, Unit);
	P.Fill(FDEHoloPainter::Rect(-2000, -2000, 5920, 5080), Hex(0x0B1424));
	P.Next();
	P.Text(Left, 40, T(TEXT("8개 환경 동시 구동"), TEXT("Eight environments at once")), 30, White, EFont::Bold);
	P.Text(1887, 40, T(TEXT("같은 열의 위아래는 시작 배치·역할·상대가 같은 한 쌍입니다. 경기장을 누르면 분할 비교로 갑니다."),
		TEXT("Each column is a pair with the same start, roles and opponent. Click a court to compare the pair.")), 16, Muted, EFont::Regular, 1.f);

	UDEGridView* Grid = Director->GetGrid();
	Grid->SetFeedSize(FIntPoint(FMath::RoundToInt(W * Unit * PixelScale), FMath::RoundToInt(FeedH * Unit * PixelScale)));
	const TArray<FDEGridCell>& Cells = Grid->GetCells();
	for (int32 Row = 0; Row < 2; ++Row)
	{
		const float Top = 74 + Row * 470;
		const FLinearColor Tint = Row ? Teal : Gold;
		P.Next();
		P.Fill(FDEHoloPainter::Rect(Left, Top, 1854, 34), { Row ? Hex(0x0E3440) : Hex(0x3A2C12), Hex(0x0B1424), Hex(0x0B1424), Row ? Hex(0x0E3440) : Hex(0x3A2C12) });
		P.Fill(FDEHoloPainter::Rect(Left, Top, 6, 34), Tint);
		P.Text(Left + 20, Top + 17, Row ? T(TEXT("학습된 동적 가중치"), TEXT("LEARNED · DYNAMIC WEIGHTS")) : T(TEXT("수동 고정 가중치"), TEXT("MANUAL · FIXED WEIGHTS")), 20, Tint, EFont::Bold);

		for (int32 Column = 0; Column < 4; ++Column)
		{
			const int32 Index = Row * 4 + Column;
			if (!Cells.IsValidIndex(Index)) continue;
			const FDEGridCell& Cell = Cells[Index];
			const ADEMatchManager* Court = Cell.Court.Get();
			if (!Court) continue;
			const float X = Left + Column * Pitch;
			const float Y = Top + 40;

			P.Next();
			P.Fill(FDEHoloPainter::Rect(X, Y, W, 40), Hex(0x17233F));
			P.Text(X + 12, Y + 20, FString::Printf(TEXT("%s %d"), T(TEXT("환경"), TEXT("ENV")), Column * 2 + Row), 16, Muted, EFont::Medium);
			P.Text(X + 206, Y + 20, FString::Printf(TEXT("%03d"), Court->GetFinalTeamScore(1)), 22, Blue, EFont::Mono, 1.f);
			P.Text(X + 228, Y + 20, TEXT(":"), 20, Muted, EFont::Mono, 0.5f);
			P.Text(X + 250, Y + 20, FString::Printf(TEXT("%03d"), Court->GetFinalTeamScore(0)), 22, Red, EFont::Mono);
			P.Text(X + W - 12, Y + 20, Clock(Court), 18, White, EFont::Mono, 1.f);

			const float FeedY = Y + 40;
			if (Cell.Feed) P.Image(Cell.Brush, X, FeedY, W, FeedH, true);
			P.Next();
			auto Place = [&](const FVector& World, V2& Out)
			{
				V2 UV;
				if (!DEProjectToFeed(Cell.Camera, W / FeedH, World, UV)) return false;
				Out = V2(X + UV.X * W, FeedY + UV.Y * FeedH);
				return true;
			};
			for (const ADECapturePoint* Point : Court->GetCapturePoints())
			{
				V2 At;
				if (!IsValid(Point) || !Place(Point->GetActorLocation(), At)) continue;
				const FLinearColor Color = Team(Point->GetOwnership());
				P.Fill(FDEHoloPainter::Rect(At.X - 10, At.Y - 10, 20, 20), Fade(Color, 0.85f));
				P.Outline(FDEHoloPainter::Rect(At.X - 10, At.Y - 10, 20, 20), White, 1.f);
				P.Text(At.X, At.Y, FString::Chr(Point->GetLetter()), 13, Navy, EFont::Bold, 0.5f);
			}
			P.Next();
			for (const ADEAgent* Agent : Court->GetAllAgents())
			{
				V2 At;
				if (!IsValid(Agent) || !Agent->IsAlive() || !Place(Agent->GetActorLocation(), At)) continue;
				const float R = 5.f;
				P.Fill({ At + V2(-R, 0), At + V2(0, -R), At + V2(R, 0), At + V2(0, R) }, TeamText(Agent->GetTeamID_Implementation()));
				P.Outline({ At + V2(-R, 0), At + V2(0, -R), At + V2(R, 0), At + V2(0, R) }, White, 1.f);
			}
			if (Court->HasMatchEnded())
			{
				const int32 Winner = Court->GetFinalWinnerTeamID();
				P.Next();
				P.Fill(FDEHoloPainter::Rect(X, FeedY, W, FeedH), Hex(0x070D1A, 0.55f));
				P.Text(X + W * 0.5f, FeedY + FeedH * 0.5f, Winner == 1 ? T(TEXT("BLUE 승리"), TEXT("BLUE WINS")) : Winner == 0 ? T(TEXT("RED 승리"), TEXT("RED WINS")) : T(TEXT("무승부"), TEXT("DRAW")),
					28, TeamText(Winner), EFont::Bold, 0.5f);
			}
			const bool bHover = Hovered(P, X, Y, W, FeedH + 40);
			P.Next();
			P.Outline(FDEHoloPainter::Rect(X, Y, W, FeedH + 40), bHover ? White : Fade(Tint, 0.6f), bHover ? 2.f : 1.2f, bHover ? 8.f : 0.f);
			Region(P, X, Y, W, FeedH + 40, EAction::Pair, Column);
		}
	}
	Toolbar(P, 1024, 36, 960);
}

// ---------------------------------------------------------------------------
// Free camera, results, help
// ---------------------------------------------------------------------------

void SDEDemoScreen::DrawWatch(FDEHoloPainter& P, const V2& Size, float Unit) const
{
	const V2 Free = Size - V2(1920, 1080) * Unit;
	P.SetView(FVector2f::ZeroVector, 1.f);
	DrawCandidates(P, Director->GetCandidates(0), 6.f * Unit, [this](const FVector& World, V2& Out)
	{
		FVector2D Pixel;
		if (!Controller->ProjectWorldLocationToScreen(World, Pixel, true)) return false;
		Out = V2(Pixel) / PixelScale;
		return true;
	});

	const ADEMatchManager* Court = Controller->GetCourt();
	const bool bFixed = DECourts::SourceOf(Court) == EDEWeightSource::HandSet;
	const FLinearColor Tint = bFixed ? Gold : Teal;
	P.SetView(V2(Free.X * 0.5f, 0), Unit);
	P.Next();
	P.Fill(FDEHoloPainter::Rect(800, 112, 320, 30), bFixed ? Hex(0x3A2C12, 0.88f) : Hex(0x0E3440, 0.88f));
	P.Outline(FDEHoloPainter::Rect(800, 112, 320, 30), Tint, 1.2f);
	P.Text(960, 127, bFixed ? T(TEXT("BLUE: 수동 고정 가중치"), TEXT("BLUE: MANUAL · FIXED")) : T(TEXT("BLUE: 학습된 동적 가중치"), TEXT("BLUE: LEARNED · DYNAMIC")), 16, Tint, EFont::Bold, 0.5f);
	P.SetView(V2(Free.X, 0), Unit);
	const float X = 1716;
	P.Next();
	Button(P, X, 88, 180, 32, T(TEXT("메뉴"), TEXT("Menu")), TEXT("Esc"), EAction::Mode, static_cast<int32>(EDEDemoMode::Menu));
	Button(P, X, 126, 180, 32, T(TEXT("다시 시작"), TEXT("Restart")), TEXT("R"), EAction::Restart);
	Button(P, X, 164, 180, 32, Director->IsPaused() ? T(TEXT("계속"), TEXT("Resume")) : T(TEXT("일시정지"), TEXT("Pause")), TEXT("P"), EAction::Pause, 0, Director->IsPaused());
	Button(P, X, 202, 180, 32, FString::Printf(TEXT("%s %d×"), T(TEXT("속도"), TEXT("Speed")), Director->GetSpeed()), TEXT("F"), EAction::Speed, 0, Director->GetSpeed() > 1);
	Button(P, X, 240, 180, 32, T(TEXT("EQS 후보"), TEXT("EQS scores")), TEXT("E"), EAction::Candidates, 0, Director->AreCandidatesShown());
}

void SDEDemoScreen::DrawResults(FDEHoloPainter& P, const V2& Size, float Unit) const
{
	Page(P, Size, Unit, T(TEXT("실험 결과"), TEXT("Experiment results")));
	P.Text(160, 206, T(TEXT("동적 가중치(D)와 평균 고정 가중치(M)의 점수 차이. 같은 시작 조건으로 짝지은 경기, 막대는 95% 구간"),
		TEXT("Score difference between dynamic (D) and average fixed (M) weights. Matches paired by starting conditions, bars are 95% intervals")), 20, Muted, EFont::Regular);

	// -60 to 140 points.
	auto Px = [](float Points) { return 620.f + (Points + 60.f) * 4.6f; };
	P.Next();
	for (int32 Tick = -50; Tick <= 125; Tick += 25)
	{
		P.Line({ V2(Px(Tick), 260), V2(Px(Tick), 470) }, Tick ? Fade(Steel, 0.6f) : White, Tick ? 1.f : 2.f);
		P.Text(Px(Tick), 490, Tick ? FString::Printf(TEXT("%+d"), Tick) : FString(TEXT("0")), 15, Tick ? Muted : White, EFont::Mono, 0.5f);
	}
	P.Text(Px(0) - 12, 518, T(TEXT("← 고정이 높음"), TEXT("← fixed higher")), 15, Muted, EFont::Regular, 1.f);
	P.Text(Px(0) + 12, 518, T(TEXT("동적이 높음 →"), TEXT("dynamic higher →")), 15, Muted, EFont::Regular);
	struct FRun { const TCHAR* Name; const TCHAR* Matches; float Mean, Low, High; };
	const FRun Runs[] = {
		{ T(TEXT("실험 1 (r1)"), TEXT("Experiment 1 (r1)")), T(TEXT("전체 552경기, 군마다 144경기 비교"), TEXT("552 matches, 144 compared per arm")), 65.9f, 19.5f, 115.0f },
		{ T(TEXT("실험 2 (r2)"), TEXT("Experiment 2 (r2)")), T(TEXT("전체 528경기, 군마다 144경기 비교"), TEXT("528 matches, 144 compared per arm")), 23.3f, -11.3f, 55.7f } };
	for (int32 i = 0; i < 2; ++i)
	{
		const float Y = 310 + i * 100;
		const FRun& R = Runs[i];
		P.Next();
		P.Text(160, Y - 14, R.Name, 24, White, EFont::Bold);
		P.Text(160, Y + 16, R.Matches, 16, Muted, EFont::Regular);
		P.Line({ V2(Px(R.Low), Y), V2(Px(R.High), Y) }, Teal, 5.f, 6.f);
		for (float End : { R.Low, R.High }) P.Line({ V2(Px(End), Y - 11), V2(Px(End), Y + 11) }, Teal, 3.f);
		P.Next();
		P.Fill({ V2(Px(R.Mean) - 10, Y), V2(Px(R.Mean), Y - 10), V2(Px(R.Mean) + 10, Y), V2(Px(R.Mean), Y + 10) }, White);
		P.Text(1760, Y, FString::Printf(TEXT("%+.1f  [%+.1f, %+.1f]"), R.Mean, R.Low, R.High), 20, White, EFont::Mono, 1.f);
	}

	const TCHAR* const Ko[] = {
		TEXT("실험 2의 구간은 0을 포함합니다. 두 결과를 함께 보면 동적 가중치가 고정 가중치보다 낫다고 단정할 수 없습니다."),
		TEXT("사람이 정한 가중치(H)와의 차이는 실험 1에서 +438.9 [+399.2, +481.2]였습니다. 실험 2에서는 이 비교를 하지 않았습니다."),
		TEXT("두 실험은 Crosscourt 맵에서 했습니다. 정책은 다른 맵에서 학습했습니다."),
		TEXT("두 실험의 킬 점수는 모두 0입니다. 당시에는 공격 능력이 사라지는 결함이 있었고, 이후 고쳤습니다."),
		TEXT("이 데모는 결함을 고친 뒤의 빌드로 Skyreach 맵에서 돕니다. 여기서 나오는 점수를 위 실험과 합치거나 비교하지 마세요.") };
	const TCHAR* const En[] = {
		TEXT("The second interval includes zero. Taken together, the results do not establish that dynamic weights beat fixed ones."),
		TEXT("Against the hand-set weights (H), experiment 1 measured +438.9 [+399.2, +481.2]. Experiment 2 did not repeat that comparison."),
		TEXT("Both experiments used the Crosscourt map. The policy was trained on a different map."),
		TEXT("Kill scores were zero in both. A bug removed the attack ability at the time; it has been fixed since."),
		TEXT("This demo runs the repaired build on the Skyreach map. Do not pool or compare its scores with the experiments.") };
	P.Next();
	for (int32 i = 0; i < 5; ++i)
	{
		const float Y = 610 + i * 56;
		P.Fill(FDEHoloPainter::Rect(160, Y - 12, 5, 24), i == 0 ? Gold : Violet);
		P.Text(184, Y, Director->IsKorean() ? Ko[i] : En[i], 20, i == 0 ? White : Hex(0xD3DBEC), i == 0 ? EFont::Bold : EFont::Regular);
	}
}

void SDEDemoScreen::DrawHelp(FDEHoloPainter& P, const V2& Size, float Unit) const
{
	Page(P, Size, Unit, T(TEXT("조작 안내"), TEXT("Controls")));
	struct FLine { const TCHAR* Key; const TCHAR* Text; };
	const FLine Lines[] = {
		{ nullptr, T(TEXT("공통"), TEXT("Everywhere")) },
		{ TEXT("Esc"), T(TEXT("한 단계 뒤로, 메뉴로"), TEXT("Step back, then the menu")) },
		{ TEXT("R"), T(TEXT("경기 다시 시작 (8개 환경 화면에서는 모두)"), TEXT("Restart the match (all of them on the overview)")) },
		{ TEXT("P / F / M"), T(TEXT("일시정지 / 속도 1배·2배 / 소리 켬·끔"), TEXT("Pause / speed 1x or 2x / sound on or off")) },
		{ nullptr, T(TEXT("분할 비교"), TEXT("Split comparison")) },
		{ TEXT("LMB"), T(TEXT("왼쪽 막대 끌기: 수동 가중치 바꾸기. 역할 이름: 보는 역할. A~E: 그 거점 보기"), TEXT("Drag a left bar: change a fixed weight. Role name: next role. A to E: watch that point")) },
		{ TEXT("G"), T(TEXT("왼쪽 가중치: 사람이 정한 값(H) / 정책 평균(M)"), TEXT("Left weights: hand-set (H) or policy average (M)")) },
		{ TEXT("N"), T(TEXT("다른 경기 쌍 보기"), TEXT("Next pair of matches")) },
		{ TEXT("E"), T(TEXT("EQS 후보 위치와 점수 표시"), TEXT("Show EQS candidates and their scores")) },
		{ nullptr, T(TEXT("자유 관전"), TEXT("Free camera")) },
		{ TEXT("WASD"), T(TEXT("이동. 휠로 속도, 오른쪽 버튼을 누른 채 시점 회전"), TEXT("Move. Wheel changes speed, hold the right button to look")) },
		{ TEXT("LMB"), T(TEXT("NPC 선택. 왼쪽 초상화를 누르면 3인칭"), TEXT("Select an NPC. A portrait on the left opens third person")) },
		{ TEXT("1 2 3"), T(TEXT("다음 NPC / 자유 카메라 / 같은 역할의 다음 NPC"), TEXT("Next NPC / free camera / next NPC of the same role")) } };
	float Y = 222;
	P.Next();
	for (const FLine& Line : Lines)
	{
		if (!Line.Key)
		{
			Y += 14;
			P.Text(160, Y, Line.Text, 24, Teal, EFont::Bold);
			Y += 48;
			continue;
		}
		P.Fill(FDEHoloPainter::Rect(184, Y - 18, 100, 36), Hex(0x17233F));
		P.Outline(FDEHoloPainter::Rect(184, Y - 18, 100, 36), Steel, 1.2f);
		P.Text(234, Y, Line.Key, 17, White, EFont::Mono, 0.5f);
		P.Text(312, Y, Line.Text, 20, Hex(0xD3DBEC), EFont::Regular);
		Y += 50;
	}
}

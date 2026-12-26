#include "Actors/DECapturePoint.h"
#include "Characters/DEAgent.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "EngineUtils.h"
#include "Framework/Application/SlateApplication.h"
#include "Misc/AutomationTest.h"
#include "Player/DESpectatorController.h"
#include "Team/DEMatchManager.h"
#include "Widgets/SViewport.h"

#if WITH_DEV_AUTOMATION_TESTS

/**
 * Real mouse and key events through Slate, in a running -game session with an arena open:
 * -game -RenderOffscreen -ExecCmds="Automation RunTests DE.Spectator.Input; Quit"
 */
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDESpectatorInputTest, "DE.Spectator.Input",
	EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

namespace
{
	struct FSpectatorSession
	{
		TWeakObjectPtr<ADESpectatorController> Player;
		TWeakObjectPtr<ADEAgent> Agent;
		TWeakObjectPtr<ADEMatchManager> Court;
		FVector2D Cursor = FVector2D::ZeroVector;
		float Yaw = 0.f;

		TSharedPtr<SViewport> Viewport() const { return GEngine->GameViewport->GetGameViewportWidget(); }

		void Pointer(FKey Button, bool bDown, const FVector2D& Delta = FVector2D::ZeroVector)
		{
			FSlateApplication& Slate = FSlateApplication::Get();
			const FVector2D At = FVector2D(Viewport()->GetTickSpaceGeometry().LocalToAbsolute(FVector2D::ZeroVector)) + Cursor;
			TSet<FKey> Pressed;
			if (bDown) Pressed.Add(Button);
			const FPointerEvent Event(0, At, At - Delta, Pressed, Button, 0, FModifierKeysState());
			Slate.SetCursorPos(At);
			if (!Delta.IsZero())
			{
				const FPointerEvent Raw(0, At, At, Delta, Pressed, FModifierKeysState());
				Slate.ProcessMouseMoveEvent(Raw);
			}
			else if (bDown)
			{
				Slate.ProcessMouseMoveEvent(FPointerEvent(0, At, At, TSet<FKey>(), FKey(), 0, FModifierKeysState()));
				Slate.ProcessMouseButtonDownEvent(GEngine->GameViewport->GetWindow()->GetNativeWindow(), Event);
			}
			else
			{
				Slate.ProcessMouseButtonUpEvent(Event);
			}
		}

		void Click(const FVector2D& Pixel)
		{
			Cursor = Pixel;
			Pointer(EKeys::LeftMouseButton, true);
			Pointer(EKeys::LeftMouseButton, false);
		}

		bool Key(FKey InKey, bool bRepeat = false)
		{
			const FKeyEvent Event(InKey, FModifierKeysState(), 0, bRepeat, 0, 0);
			const bool bHandled = FSlateApplication::Get().ProcessKeyDownEvent(Event);
			if (!bRepeat) FSlateApplication::Get().ProcessKeyUpEvent(Event);
			return bHandled;
		}

		/** A point of the 1920 x 1080 layout that is pinned to the left (0) or right (1) edge. */
		FVector2D Layout(float X, float Y, float AlignX, float AlignY) const
		{
			FVector2D Size;
			GEngine->GameViewport->GetViewportSize(Size);
			const float Unit = FMath::Min(Size.X / 1920.f, Size.Y / 1080.f);
			return (Size - FVector2D(1920, 1080) * Unit) * FVector2D(AlignX, AlignY) + FVector2D(X, Y) * Unit;
		}

		FVector2D OnScreen(const FVector& World) const
		{
			FVector2D Pixel(-1, -1);
			Player->ProjectWorldLocationToScreen(World, Pixel, true);
			return Pixel;
		}
	};
}

bool FDESpectatorInputTest::RunTest(const FString& Parameters)
{
	TSharedRef<FSpectatorSession> S = MakeShared<FSpectatorSession>();

	// Each step runs a few frames after the one before, so input is processed and the screen redrawn.
	auto Step = [this, S](TFunction<void()> Body)
	{
		TSharedRef<int32> Frames = MakeShared<int32>(0);
		AddCommand(new FFunctionLatentCommand([this, S, Frames, Body]()
		{
			if (++*Frames < 8) return false;
			if (!HasAnyErrors()) Body();
			return true;
		}));
	};

	TSharedRef<double> Deadline = MakeShared<double>(FPlatformTime::Seconds() + 60.0);
	AddCommand(new FFunctionLatentCommand([this, S, Deadline]()
	{
		UWorld* World = GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
		ADESpectatorController* Player = World ? Cast<ADESpectatorController>(World->GetFirstPlayerController()) : nullptr;
		ADEMatchManager* Court = Player ? Player->GetCourt() : nullptr;
		if (Court && Player->GetPawn() && Court->GetAllAgents().Num() >= 10)
		{
			S->Player = Player;
			S->Court = Court;
			return true;
		}
		if (FPlatformTime::Seconds() < *Deadline) return false;
		AddError(TEXT("Needs an arena with a spectator and ten agents"));
		return true;
	}));

	Step([this, S]()
	{
		S->Agent = S->Court->GetAllAgents()[6];
		const FVector At = S->Agent->GetActorLocation();
		S->Player->GetPawn()->SetActorLocation(At + FVector(420, 0, 200));
		S->Player->SetControlRotation(FRotator(-18, 180, 0));
		FSlateApplication::Get().SetAllUserFocusToGameViewport();
	});
	Step([this, S]()
	{
		S->Click(S->OnScreen(S->Agent->GetActorLocation()));
	});
	Step([this, S]()
	{
		TestTrue(TEXT("Clicking an NPC selects it"), S->Player->GetSelectedAgent() == S->Agent);
		TestNull(TEXT("Selecting keeps the free camera"), S->Player->GetObservedCharacter());
		S->Yaw = S->Player->GetControlRotation().Yaw;
		S->Cursor = S->Layout(960, 640, 0.5f, 0.5f);
		S->Pointer(EKeys::RightMouseButton, true);
	});
	Step([this, S]() { S->Pointer(EKeys::RightMouseButton, true, FVector2D(60, 0)); });
	Step([this, S]()
	{
		S->Pointer(EKeys::RightMouseButton, false);
		TestTrue(TEXT("Dragging with the right button looks around"),
			FMath::Abs(FRotator::NormalizeAxis(S->Player->GetControlRotation().Yaw - S->Yaw)) > 0.5f);
		TestTrue(TEXT("Looking around keeps the selection"), S->Player->GetSelectedAgent() == S->Agent);
		// Second portrait of the Red group.
		S->Click(S->Layout(150, 616, 0.f, 0.5f));
	});
	Step([this, S]()
	{
		const ADEAgent* Viewed = S->Player->GetObservedCharacter();
		TestTrue(TEXT("A portrait opens the third-person view of that NPC"), Viewed && Viewed == S->Court->GetAllAgents()[1]);
		S->Key(EKeys::Tab);
	});
	Step([this, S]()
	{
		TestFalse(TEXT("The comparison does not open in third person"), S->Player->IsComparing());
		TestTrue(TEXT("Esc is taken"), S->Key(EKeys::Escape));
		TestTrue(TEXT("A held Esc is swallowed"), S->Key(EKeys::Escape, true));
	});
	Step([this, S]()
	{
		TestNull(TEXT("Esc returns to the free camera"), S->Player->GetObservedCharacter());
		TestNotNull(TEXT("The NPC stays selected"), S->Player->GetSelectedAgent());
		// Its information panel has a third-person button too.
		S->Click(S->Layout(800, 1003, 0.5f, 1.f));
	});
	Step([this, S]()
	{
		TestTrue(TEXT("The information panel opens the third-person view"), S->Player->GetObservedCharacter() == S->Court->GetAllAgents()[1]);
		S->Key(EKeys::Escape);
	});
	Step([this, S]() { S->Click(S->Layout(1750, 50, 1.f, 0.f)); });
	Step([this, S]()
	{
		TestTrue(TEXT("The button opens the comparison"), S->Player->IsComparing());
		TestTrue(TEXT("Esc is taken"), S->Key(EKeys::Escape));
	});
	Step([this, S]()
	{
		TestFalse(TEXT("Esc closes the comparison"), S->Player->IsComparing());
		TestTrue(TEXT("The world is drawn again"), GEngine->GameViewport->EngineShowFlags.StaticMeshes != 0);
		S->Key(EKeys::Tab);
	});
	Step([this, S]()
	{
		TestTrue(TEXT("Tab opens the comparison"), S->Player->IsComparing());
		S->Key(EKeys::Tab);
	});
	Step([this, S]()
	{
		TestFalse(TEXT("Tab closes the comparison"), S->Player->IsComparing());
		TestTrue(TEXT("Esc clears the selection"), S->Key(EKeys::Escape) && !S->Player->GetSelectedAgent());
		TestFalse(TEXT("With nothing open Esc is left alone"), S->Player->GoBack());
	});
	return true;
}

#endif

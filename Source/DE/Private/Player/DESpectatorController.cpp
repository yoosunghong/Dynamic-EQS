// Copyright Epic Games, Inc. All Rights Reserved.

#include "Player/DESpectatorController.h"
#include "DECompareView.h"
#include "../Demo/DEDemoDirector.h"
#include "../Demo/DEDemoSound.h"
#include "Characters/DEAgent.h"
#include "Player/DESpectatorHUD.h"
#include "../UI/SDESpectatorScreen.h"
#include "Team/DEMatchManager.h"
#include "Camera/CameraComponent.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "Framework/Application/IInputProcessor.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/SViewport.h"
#include "Components/WidgetComponent.h"
#include "EngineUtils.h"
#include "TimerManager.h"
#include "Math/RandomStream.h"
#include "GameFramework/SpectatorPawn.h"
#include "GameFramework/FloatingPawnMovement.h"

class FDEEscapeKey : public IInputProcessor
{
public:
	explicit FDEEscapeKey(ADESpectatorController* InOwner) : Owner(InOwner) {}

	virtual void Tick(const float, FSlateApplication&, TSharedRef<ICursor>) override {}

	virtual bool HandleKeyDownEvent(FSlateApplication&, const FKeyEvent& Event) override
	{
		if (Event.GetKey() != EKeys::Escape) return false;
		// A held key repeats: it must not go on to close the next thing, or the session.
		if (!Event.IsRepeat())
		{
			bTaken = IsViewportFocused() && Owner->GoBack();
		}
		return bTaken;
	}

private:
	bool IsViewportFocused() const
	{
		const ULocalPlayer* Player = Owner.IsValid() ? Owner->GetLocalPlayer() : nullptr;
		const TSharedPtr<SViewport> Viewport = Player && Player->ViewportClient ? Player->ViewportClient->GetGameViewportWidget() : nullptr;
		return Viewport && Viewport->HasAnyUserFocusOrFocusedDescendants();
	}

	TWeakObjectPtr<ADESpectatorController> Owner;
	bool bTaken = false;
};

ADESpectatorController::ADESpectatorController()
{
	bAutoManageActiveCameraTarget = false;
	PrimaryActorTick.bCanEverTick = true;
	CurrentSpectatorSpeed = BaseSpectatorSpeed;
}

void ADESpectatorController::BeginPlay()
{
	Super::BeginPlay();

	CurrentSpectatorSpeed = BaseSpectatorSpeed;
	ApplySpectatorSpeed(CurrentSpectatorSpeed);

	CompareView = NewObject<UDECompareView>(this);

	// The cursor stays on screen to pick NPCs and portraits; the right button looks around.
	bShowMouseCursor = true;
	// With this capture mode the viewport drops left clicks, so SDESpectatorScreen takes them.
	FInputModeGameAndUI Mode;
	Mode.SetHideCursorDuringCapture(true);
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	SetInputMode(Mode);
	if (UGameViewportClient* Viewport = GetWorld()->GetGameViewport())
	{
		Viewport->SetMouseCaptureMode(EMouseCaptureMode::CaptureDuringRightMouseDown);
	}
	if (IsLocalController() && FSlateApplication::IsInitialized())
	{
		EscapeKey = MakeShared<FDEEscapeKey>(this);
		FSlateApplication::Get().RegisterInputPreProcessor(EscapeKey);
	}
}

void ADESpectatorController::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (EscapeKey && FSlateApplication::IsInitialized())
	{
		FSlateApplication::Get().UnregisterInputPreProcessor(EscapeKey);
	}
	EscapeKey.Reset();
	if (CompareView)
	{
		CompareView->Close();
	}
	Super::EndPlay(EndPlayReason);
}

void ADESpectatorController::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);

	if (bIsBlending)
	{
		BlendElapsed += DeltaTime;
		if (BlendElapsed >= ViewBlendTime)
		{
			bIsBlending = false;
		}
	}

	if (CompareView)
	{
		CompareView->Update(DeltaTime);
	}

	// Mouse orbit while watching an agent. Deltas only arrive while the right button holds the capture.
	// GetInputMouseDelta reads raw viewport hardware deltas — reliable with both Legacy and Enhanced Input.
	if (bCameraActive && IsValid(CurrentTarget))
	{
		float DeltaX = 0.f, DeltaY = 0.f;
		GetInputMouseDelta(DeltaX, DeltaY);

		if (!FMath::IsNearlyZero(DeltaX) || !FMath::IsNearlyZero(DeltaY))
		{
			FixedCameraRotation.Yaw  += DeltaX * MouseSensitivity;
			FixedCameraRotation.Pitch = FMath::Clamp(
				FixedCameraRotation.Pitch + DeltaY * MouseSensitivity,  // add: mouse down = camera down
				PitchMin, PitchMax);
		}
	}
}

void ADESpectatorController::SetupInputComponent()
{
	Super::SetupInputComponent();

	if (!InputComponent) return;

	InputComponent->BindKey(EKeys::One, IE_Pressed,  this, &ADESpectatorController::OnCameraKeyPressed);
	InputComponent->BindKey(EKeys::One, IE_Released, this, &ADESpectatorController::OnCameraKeyReleased);
	InputComponent->BindKey(EKeys::Two,   IE_Pressed, this, &ADESpectatorController::OnDisableCameraPressed);
	InputComponent->BindKey(EKeys::Three, IE_Pressed, this, &ADESpectatorController::OnSameClassKeyPressed);

	InputComponent->BindKey(EKeys::Tab, IE_Pressed, this, &ADESpectatorController::ToggleCompare);

	// Mouse wheel — adjust spectator movement speed
	InputComponent->BindKey(EKeys::MouseScrollUp,   IE_Pressed, this, &ADESpectatorController::OnSpeedUp);
	InputComponent->BindKey(EKeys::MouseScrollDown, IE_Pressed, this, &ADESpectatorController::OnSpeedDown);

	if (DEDemo::IsEnabled())
	{
		for (const FKey& Key : { EKeys::R, EKeys::P, EKeys::F, EKeys::E, EKeys::G, EKeys::N, EKeys::M })
		{
			FInputKeyBinding Binding(Key, IE_Pressed);
			Binding.KeyDelegate.GetDelegateWithKeyForManualSet().BindUObject(this, &ADESpectatorController::OnDemoKey);
			Binding.bExecuteWhenPaused = true;
			InputComponent->KeyBindings.Add(Binding);
		}
	}
}

// ---------------------------------------------------------------------------
// Input Callbacks
// ---------------------------------------------------------------------------

void ADESpectatorController::OnDemoKey(FKey Key)
{
	ADEDemoDirector* Demo = ADEDemoDirector::Get(GetWorld());
	if (!Demo) return;
	if (Key == EKeys::M)
	{
		Demo->ToggleSound();
		return;
	}
	const EDEDemoMode Mode = Demo->GetMode();
	const bool bMatch = Mode == EDEDemoMode::Compare || Mode == EDEDemoMode::Grid || Mode == EDEDemoMode::Watch;
	if (!bMatch) return;
	if (Key == EKeys::R) Demo->Restart();
	else if (Key == EKeys::P) Demo->TogglePause();
	else if (Key == EKeys::F) Demo->CycleSpeed();
	else if (Key == EKeys::E && Mode != EDEDemoMode::Grid) Demo->ToggleCandidates();
	else if (Key == EKeys::G && Mode == EDEDemoMode::Compare) Demo->CycleFixedWeights();
	else if (Key == EKeys::N && Mode == EDEDemoMode::Compare) Demo->ShowPair(Demo->GetPair() + 1);
}

void ADESpectatorController::OnCameraKeyPressed()
{
	const ADEDemoDirector* Demo = ADEDemoDirector::Get(GetWorld());
	if (IsComparing() || (Demo && Demo->GetMode() != EDEDemoMode::Watch)) return;
	bIsKeyHeld = true;

	// Collect / refresh the agent list every press
	CollectAgents();

	if (AllAgents.IsEmpty()) return;

	// Immediately switch to the next agent in class order (Strike → Vanguard → Support)
	SwitchToNextClassAgent();

	// Start hold-detection timer — if still held after HoldThreshold, begin cycling
	GetWorldTimerManager().SetTimer(
		HoldTimerHandle,
		this,
		&ADESpectatorController::OnHoldTimerFired,
		HoldThreshold,
		false
	);
}

void ADESpectatorController::OnCameraKeyReleased()
{
	bIsKeyHeld = false;

	// Cancel hold-detection timer (key was released before hold threshold)
	GetWorldTimerManager().ClearTimer(HoldTimerHandle);

	// Stop cycling
	if (bIsCycling)
	{
		GetWorldTimerManager().ClearTimer(CycleTimerHandle);
		bIsCycling = false;
	}
}

void ADESpectatorController::OnDisableCameraPressed()
{
	DisableCamera();
}

void ADESpectatorController::OnSameClassKeyPressed()
{
	// Requires an active target to establish the class/team/env context
	if (!bCameraActive || !IsValid(CurrentTarget)) return;

	CollectAgents();

	const EDEClassType TargetClass = CurrentTarget->GetCommandedClass();
	const int32        TargetTeam  = CurrentTarget->GetTeamID_Implementation();
	const int32        TargetEnv   = CurrentTarget->Execute_GetEnvID(CurrentTarget);

	// Collect all candidates: same class, same team, same env, alive, not the current one
	TArray<ADEAgent*> Candidates;
	for (ADEAgent* Agent : AllAgents)
	{
		if (!IsValid(Agent) || !Agent->IsAlive())                    continue;
		if (Agent == CurrentTarget)                                  continue;
		if (Agent->GetCommandedClass()            != TargetClass)    continue;
		if (Agent->GetTeamID_Implementation()	  != TargetTeam)     continue;
		if (Agent->Execute_GetEnvID(Agent)        != TargetEnv)      continue;
		Candidates.Add(Agent);
	}

	if (Candidates.IsEmpty()) return;  // No other agent of the same class found

	// Pick the candidate that comes right after the current one in AllAgents order,
	// wrapping around so repeated presses cycle through all matches.
	const int32 CurrentIdx = AllAgents.IndexOfByKey(CurrentTarget);
	ADEAgent* Next = nullptr;

	// Search forward from the position after CurrentTarget
	for (int32 i = 1; i <= AllAgents.Num(); ++i)
	{
		ADEAgent* Candidate = AllAgents[(CurrentIdx + i) % AllAgents.Num()];
		if (Candidates.Contains(Candidate))
		{
			Next = Candidate;
			break;
		}
	}

	if (Next)
	{
		SwitchToAgent(Next);
	}
}

// ---------------------------------------------------------------------------
// Selection, third person, comparison
// ---------------------------------------------------------------------------

void ADESpectatorController::ClickAt(FVector2D Pixel)
{
	const ADEDemoDirector* Demo = ADEDemoDirector::Get(GetWorld());
	const ADESpectatorHUD* Screen = Cast<ADESpectatorHUD>(GetHUD());
	const FDEScreenHit Hit = Screen ? Screen->HitTest(Pixel) : FDEScreenHit();
	switch (Hit.Action)
	{
	case EDEScreenAction::ViewAgent:
		if (const ADEMatchManager* Court = GetCourt())
		{
			if (Court->GetAllAgents().IsValidIndex(Hit.Value)) ViewAgent(Court->GetAllAgents()[Hit.Value]);
		}
		return;
	case EDEScreenAction::OpenCompare:
		ToggleCompare();
		return;
	case EDEScreenAction::CompareRole:
		CompareView->NextRole();
		if (Demo) Demo->PlaySound(EDESound::Click);
		return;
	case EDEScreenAction::ComparePoint:
		CompareView->TogglePoint(Hit.Value);
		if (Demo) Demo->PlaySound(EDESound::Click);
		return;
	default:
		break;
	}

	if (!bCameraActive && !IsComparing())
	{
		ADEAgent* Agent = FindAgentAt(Pixel);
		SelectAgent(Agent);
		if (Demo && Agent) Demo->PlaySound(EDESound::Select);
	}
}

ADEAgent* ADESpectatorController::FindAgentAt(const FVector2D& Pixel) const
{
	const ADEMatchManager* Court = GetCourt();
	if (!Court) return nullptr;

	ADEAgent* Best = nullptr;
	double BestDistance = UE_BIG_NUMBER;
	for (ADEAgent* Agent : Court->GetAllAgents())
	{
		if (!IsValid(Agent)) continue;
		const FVector Center = Agent->GetActorLocation();
		FVector2D Feet, Head;
		if (!ProjectWorldLocationToScreen(Center - FVector(0, 0, 88), Feet, true)
			|| !ProjectWorldLocationToScreen(Center + FVector(0, 0, 96), Head, true)) continue;

		// Within the body on screen, or a few pixels of it when the body is tiny.
		const double Reach = FMath::Max(FVector2D::Distance(Feet, Head) * 0.3, 16.0);
		const double Distance = FMath::PointDistToSegment(FVector(Pixel, 0), FVector(Feet, 0), FVector(Head, 0));
		if (Distance < Reach && Distance < BestDistance)
		{
			BestDistance = Distance;
			Best = Agent;
		}
	}
	return Best;
}

void ADESpectatorController::SelectAgent(ADEAgent* Agent)
{
	SelectedAgent = Agent;
	UpdateEnvironmentVisibility(GetObservedEnvID());
}

void ADESpectatorController::ViewAgent(ADEAgent* Agent)
{
	if (!IsValid(Agent) || IsComparing()) return;
	SwitchToAgent(Agent);
}

bool ADESpectatorController::IsComparing() const
{
	return CompareView && CompareView->IsOpen();
}

void ADESpectatorController::ToggleCompare()
{
	if (!CompareView) return;
	if (ADEDemoDirector* Demo = ADEDemoDirector::Get(GetWorld()))
	{
		// The demo owns which screen is open.
		if (IsComparing()) Demo->SetMode(EDEDemoMode::Watch);
		else if (Demo->GetMode() == EDEDemoMode::Watch && !bCameraActive) Demo->SetMode(EDEDemoMode::Compare);
		return;
	}
	if (IsComparing())
	{
		CloseTop();
	}
	else if (!bCameraActive)
	{
		OpenCompare(GetCourt());
	}
}

void ADESpectatorController::OpenCompare(const ADEMatchManager* Near)
{
	CompareView->Open(Near, SelectedAgent.Get());
	SetIgnoreMoveInput(IsComparing());
	SetIgnoreLookInput(IsComparing());
}

bool ADESpectatorController::GoBack()
{
	if (ADEDemoDirector* Demo = ADEDemoDirector::Get(GetWorld()))
	{
		Demo->Back();
		return true;
	}
	return CloseTop();
}

bool ADESpectatorController::CloseTop()
{
	if (IsComparing())
	{
		CompareView->Close();
		ResetIgnoreInputFlags();
		return true;
	}
	if (bCameraActive)
	{
		DisableCamera();
		return true;
	}
	if (SelectedAgent.IsValid())
	{
		SelectAgent(nullptr);
		return true;
	}
	return false;
}

ADEMatchManager* ADESpectatorController::GetCourt() const
{
	if (bCameraActive && IsValid(CurrentTarget))
	{
		return CurrentTarget->GetMatchManager();
	}
	FVector Eye;
	FRotator Look;
	GetPlayerViewPoint(Eye, Look);
	ADEMatchManager* Nearest = nullptr;
	double Best = UE_BIG_NUMBER;
	for (ADEMatchManager* Court : DECourts::All(GetWorld()))
	{
		const double Distance = FVector::DistSquared2D(Eye, DECourts::CenterOf(Court));
		if (Distance < Best)
		{
			Best = Distance;
			Nearest = Court;
		}
	}
	return Nearest;
}

// ---------------------------------------------------------------------------
// Timer Callbacks
// ---------------------------------------------------------------------------

void ADESpectatorController::OnHoldTimerFired()
{
	if (!bIsKeyHeld) return;

	// Enter cycling mode: switch to next agent every CycleInterval seconds
	bIsCycling = true;
	GetWorldTimerManager().SetTimer(
		CycleTimerHandle,
		this,
		&ADESpectatorController::OnCycleTimerFired,
		CycleInterval,
		true   // looping
	);
}

void ADESpectatorController::OnCycleTimerFired()
{
	if (!bIsKeyHeld)
	{
		GetWorldTimerManager().ClearTimer(CycleTimerHandle);
		bIsCycling = false;
		return;
	}
	CycleToNextAgent();
}

// ---------------------------------------------------------------------------
// Speed Control
// ---------------------------------------------------------------------------

void ADESpectatorController::ApplySpectatorSpeed(float NewSpeed)
{
	if (APawn* MyPawn = GetPawn())
	{
		if (UFloatingPawnMovement* Move = MyPawn->FindComponentByClass<UFloatingPawnMovement>())
		{
			Move->MaxSpeed = NewSpeed;
		}
	}
}

void ADESpectatorController::OnSpeedUp()
{
	CurrentSpectatorSpeed = FMath::Clamp(CurrentSpectatorSpeed + SpeedStep, MinSpeed, MaxSpeed);
	ApplySpectatorSpeed(CurrentSpectatorSpeed);
}

void ADESpectatorController::OnSpeedDown()
{
	CurrentSpectatorSpeed = FMath::Clamp(CurrentSpectatorSpeed - SpeedStep, MinSpeed, MaxSpeed);
	ApplySpectatorSpeed(CurrentSpectatorSpeed);
}

// ---------------------------------------------------------------------------
// Agent Management
// ---------------------------------------------------------------------------

void ADESpectatorController::CollectAgents()
{
	AllAgents.Empty();
	if (UWorld* World = GetWorld())
	{
		for (ADEAgent* Char : TActorRange<ADEAgent>(World))
		{
			if (IsValid(Char) && Char->IsAlive() && !Char->bIsScriptedAI)
			{
				AllAgents.Add(Char);
			}
		}
	}
}

void ADESpectatorController::SwitchToNextClassAgent()
{
	if (AllAgents.IsEmpty()) return;

	// On the very first press (camera not yet active), determine the EnvID to lock onto
	// by finding the alive agent closest to the spectator pawn.
	if (!bCameraActive || LockedEnvID == -1)
	{
		FVector SpectatorLocation = FVector::ZeroVector;
		if (APawn* MyPawn = GetPawn())
		{
			SpectatorLocation = MyPawn->GetActorLocation();
		}

		float BestDistSq = MAX_FLT;
		for (ADEAgent* Agent : AllAgents)
		{
			if (!IsValid(Agent) || !Agent->IsAlive()) continue;
			const float DistSq = FVector::DistSquared(SpectatorLocation, Agent->GetActorLocation());
			if (DistSq < BestDistSq)
			{
				BestDistSq = DistSq;
				LockedEnvID = Agent->Execute_GetEnvID(Agent);
			}
		}

		// Reset class phase so the new env always starts at Strike
		CurrentClassPhase = 0;
	}

	// Search agents in the locked env for the next class in phase order.
	// Cycles through all three phases before giving up.
	ADEAgent* Found = nullptr;
	for (int32 i = 0; i < 3 && !Found; ++i)
	{
		const EDEClassType TargetClass = ClassOrder[CurrentClassPhase];
		CurrentClassPhase = (CurrentClassPhase + 1) % 3;

		for (ADEAgent* Agent : AllAgents)
		{
			if (IsValid(Agent) && Agent->IsAlive()
				&& Agent->Execute_GetEnvID(Agent) == LockedEnvID
				&& Agent->GetCommandedClass() == TargetClass)
			{
				Found = Agent;
				break;
			}
		}
	}

	if (Found)
	{
		SwitchToAgent(Found);
	}
	else
	{
		// Fallback: pick the first alive agent in the locked env
		for (ADEAgent* Agent : AllAgents)
		{
			if (IsValid(Agent) && Agent->IsAlive()
				&& Agent->Execute_GetEnvID(Agent) == LockedEnvID)
			{
				SwitchToAgent(Agent);
				return;
			}
		}
	}
}

void ADESpectatorController::CycleToNextAgent()
{
	if (AllAgents.IsEmpty()) return;

	// Advance past dead agents, wrapping around the full list
	const int32 StartIndex = CurrentAgentIndex;
	do
	{
		CurrentAgentIndex = (CurrentAgentIndex + 1) % AllAgents.Num();
	}
	while (!AllAgents[CurrentAgentIndex]->IsAlive() && CurrentAgentIndex != StartIndex);

	SwitchToAgent(AllAgents[CurrentAgentIndex]);
}

void ADESpectatorController::GetPlayerViewPoint(FVector& OutLocation, FRotator& OutRotation) const
{
	if (bCameraActive && IsValid(CurrentTarget))
	{
		// Camera follows the agent with a fixed offset and fixed rotation (locked at switch time)
		// Negate X so positive CameraOffset.X means "behind the agent"
		const FVector BehindOffset(-CameraOffset.X, CameraOffset.Y, CameraOffset.Z);
		const FVector Pivot = CurrentTarget->GetActorLocation() + FVector(0, 0, 60);
		FVector TargetLocation = CurrentTarget->GetActorLocation() + FixedCameraRotation.RotateVector(BehindOffset);
		// Stay on this side of walls and cover.
		FHitResult Hit;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(SpectatorCamera), false, CurrentTarget);
		if (GetWorld()->SweepSingleByChannel(Hit, Pivot, TargetLocation, FQuat::Identity, ECC_Camera, FCollisionShape::MakeSphere(12.f), Params))
		{
			TargetLocation = Hit.Location;
		}
		const FRotator TargetRotation = FixedCameraRotation;

		if (bIsBlending && ViewBlendTime > 0.f)
		{
			const float Alpha = FMath::Clamp(BlendElapsed / ViewBlendTime, 0.f, 1.f);
			const float SmoothAlpha = FMath::SmoothStep(0.f, 1.f, Alpha);

			OutLocation = FMath::Lerp(BlendFromLocation, TargetLocation, SmoothAlpha);
			OutRotation = FMath::Lerp(BlendFromRotation, TargetRotation, SmoothAlpha);
		}
		else
		{
			OutLocation = TargetLocation;
			OutRotation = TargetRotation;
		}
		return;
	}
	Super::GetPlayerViewPoint(OutLocation, OutRotation);
}

// ---------------------------------------------------------------------------
// Environment Visibility
// ---------------------------------------------------------------------------

int32 ADESpectatorController::GetObservedEnvID() const
{
	return (bCameraActive && IsValid(CurrentTarget))
		? CurrentTarget->Execute_GetEnvID(CurrentTarget)
		: -1;
}

void ADESpectatorController::UpdateEnvironmentVisibility(int32 ObservedEnvID)
{
	UWorld* World = GetWorld();
	if (!World) return;

	for (ADEAgent* Agent : TActorRange<ADEAgent>(World))
	{
		if (!IsValid(Agent)) continue;

		if (UWidgetComponent* Widget = Agent->OverheadWidgetComponent)
		{
			// -1 means camera off — show everything; otherwise hide other envs.
			// The selected and the viewed agent have their own displays.
			const bool bVisible = Agent != CurrentTarget && Agent != SelectedAgent.Get() &&
				((ObservedEnvID == -1) || (Agent->Execute_GetEnvID(Agent) == ObservedEnvID));
			Widget->SetHiddenInGame(!bVisible, false);
		}
	}
}

void ADESpectatorController::SwitchToAgent(ADEAgent* Agent)
{
	if (!IsValid(Agent)) return;

	// Save current camera state for blending
	if (bCameraActive && IsValid(CurrentTarget))
	{
		const FVector BehindOffsetBlend(-CameraOffset.X, CameraOffset.Y, CameraOffset.Z);
		BlendFromLocation = CurrentTarget->GetActorLocation() + FixedCameraRotation.RotateVector(BehindOffsetBlend);
		BlendFromRotation = FixedCameraRotation;
	}
	else
	{
		// First activation — blend from current spectator view
		GetPlayerViewPoint(BlendFromLocation, BlendFromRotation);
	}

	// Clear previous observation flag
	if (IsValid(CurrentTarget) && CurrentTarget != Agent)
	{
		CurrentTarget->bIsBeingObserved = false;
	}

	// The free camera waits where it was left.
	if (!bCameraActive)
	{
		SetIgnoreMoveInput(true);
		SetIgnoreLookInput(true);
	}

	CurrentTarget = Agent;
	SelectedAgent = Agent;
	bCameraActive = true;
	Agent->bIsBeingObserved = true;
	if (const ADEDemoDirector* Demo = ADEDemoDirector::Get(GetWorld())) Demo->PlaySound(EDESound::Select);

	// Lock camera rotation to the agent's current facing direction with a slight downward pitch
	FixedCameraRotation = Agent->GetActorRotation();
	FixedCameraRotation.Pitch = -15.f;

	// Start blend interpolation
	BlendElapsed = 0.f;
	bIsBlending = true;

	// View through this controller so GetPlayerViewPoint drives the camera.
	SetViewTarget(this);

	// Show overhead widgets only for agents in the same environment
	const int32 NewEnvID = Agent->Execute_GetEnvID(Agent);
	UpdateEnvironmentVisibility(NewEnvID);
	OnObservedEnvChanged.Broadcast(NewEnvID);
}

void ADESpectatorController::DisableCamera()
{
	// Clear observation flag on previous target
	if (IsValid(CurrentTarget))
	{
		CurrentTarget->bIsBeingObserved = false;
	}

	CurrentTarget        = nullptr;
	CurrentAgentIndex    = -1;
	CurrentClassPhase    = 0;
	LockedEnvID          = -1;
	bCameraActive        = false;
	bIsCycling         = false;
	ResetIgnoreInputFlags();

	GetWorldTimerManager().ClearTimer(HoldTimerHandle);
	GetWorldTimerManager().ClearTimer(CycleTimerHandle);

	// Return to default spectator view (no explicit target)
	SetViewTarget(this);

	// Restore all overhead widgets and notify Blueprints (spawn area score widgets)
	UpdateEnvironmentVisibility(-1);
	OnObservedEnvChanged.Broadcast(-1);
}

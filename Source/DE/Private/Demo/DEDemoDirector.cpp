// Copyright Epic Games, Inc. All Rights Reserved.

#include "DEDemoDirector.h"
#include "DEDemoSound.h"
#include "DEGridView.h"
#include "SDEDemoScreen.h"
#include "../Player/DECompareView.h"
#include "AudioMixerBlueprintLibrary.h"
#include "Characters/DEAgent.h"
#include "Components/DEScriptedAIComponent.h"
#include "EQS/DynamicEQSExecutor.h"
#include "Engine/Engine.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/Pawn.h"
#include "Engine/GameViewportClient.h"
#include "EngineUtils.h"
#include "GameFramework/GameUserSettings.h"
#include "HAL/FileManager.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "NNEModelData.h"
#include "Player/DESpectatorController.h"
#include "Player/DESpectatorHUD.h"
#include "Points/BoxPoint.h"
#include "Schola/DEGymConnectorManager.h"
#include "Schola/DEScholaEnvironment.h"
#include "Team/DEMatchManager.h"
#include "UObject/ConstructorHelpers.h"
#include "UnrealClient.h"

#ifndef DE_PORTABLE_DEMO
#define DE_PORTABLE_DEMO 0
#endif

namespace
{
	/** ADEScholaEnvironment::SeedEnvironment adds this per environment; pairs cancel it out. */
	constexpr int32 SeedStride = 1337;
	constexpr int32 NumCourts = ADEDemoDirector::NumPairs * 2;
	constexpr float ResultSeconds = 10.f;

	/** runs/r1/mean.json: Strike, Vanguard, Support. */
	const float MeanWeights[FDEDemoPolicy::NumRoles][FDEEQSWeightParameters::NumWeights] = {
		{ 0.361372f, 0.109167f, -0.119698f, 0.083007f, 0.029206f, 0.020619f, 0.050173f },
		{ 0.400498f, -0.149251f, -0.048247f, -0.032966f, -0.111559f, 0.094525f, 0.04526f },
		{ 0.221424f, 0.03707f, 0.073394f, -0.130839f, -0.038426f, 0.033863f, 0.034275f } };

	TMap<FString, TArray<float>> ReadObservations(const auto& States)
	{
		TMap<FString, TArray<float>> Out;
		for (const auto& State : States)
		{
			if (const FBoxPoint* Point = State.Value.Observations.template GetPtr<FBoxPoint>())
			{
				Out.Add(State.Key, Point->Values);
			}
		}
		return Out;
	}
}

bool DEDemo::IsEnabled()
{
	static const bool bEnabled = DE_PORTABLE_DEMO || FParse::Param(FCommandLine::Get(), TEXT("DEDemo"));
	return bEnabled;
}

ADEDemoDirector::ADEDemoDirector()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bTickEvenWhenPaused = true;
	static ConstructorHelpers::FObjectFinder<UNNEModelData> Strike(TEXT("/Game/Game/AI/Policy/NNE_Policy_Strike"));
	static ConstructorHelpers::FObjectFinder<UNNEModelData> Vanguard(TEXT("/Game/Game/AI/Policy/NNE_Policy_Vanguard"));
	static ConstructorHelpers::FObjectFinder<UNNEModelData> Support(TEXT("/Game/Game/AI/Policy/NNE_Policy_Support"));
	Models = { Strike.Object, Vanguard.Object, Support.Object };
}

ADEDemoDirector* ADEDemoDirector::Get(const UWorld* World)
{
	if (!World || !DEDemo::IsEnabled()) return nullptr;
	TActorIterator<ADEDemoDirector> It(World);
	return It ? *It : nullptr;
}

ADESpectatorController* ADEDemoDirector::GetController() const
{
	return Cast<ADESpectatorController>(GetWorld()->GetFirstPlayerController());
}

void ADEDemoDirector::BeginPlay()
{
	Super::BeginPlay();
	Grid = NewObject<UDEGridView>(this);
	Sound = NewObject<UDEDemoSound>(this);
	Sound->Open(this);
	bKorean = FPlatformMisc::GetDefaultLocale().StartsWith(TEXT("ko")) && !FParse::Param(FCommandLine::Get(), TEXT("DemoEnglish"));
	if (!Policy.Load(Models))
	{
		UE_LOG(LogTemp, Error, TEXT("[Demo] The learned policy could not be loaded"));
	}
	ApplyFixedWeights();

	if (UGameUserSettings* Settings = GEngine->GetGameUserSettings())
	{
		// Let the first start pick a level this PC can hold; never above High for eight live courts.
		if (Settings->GetLastGPUBenchmarkResult() < 0.f && FApp::CanEverRender())
		{
			Settings->RunHardwareBenchmark();
			Settings->ApplyHardwareBenchmarkResults();
			Settings->SetOverallScalabilityLevel(FMath::Clamp(Settings->GetOverallScalabilityLevel(), 0, 2));
			Settings->ApplySettings(false);
		}
		const int32 Level = Settings->GetOverallScalabilityLevel();
		Quality = Level < 0 ? 2 : FMath::Clamp(Level, 0, 2);
	}

	FString File;
	if (FParse::Value(FCommandLine::Get(), TEXT("DemoDump="), File))
	{
		Dump.Reset(IFileManager::Get().CreateFileWriter(*File));
	}
	FParse::Value(FCommandLine::Get(), TEXT("DemoTour="), TourFolder);
	TourStart = FPlatformTime::Seconds();
}

void ADEDemoDirector::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	Dump.Reset();
	if (Grid) Grid->Close();
	if (Sound) Sound->Close();
	UGameViewportClient* Viewport = GetWorld() ? GetWorld()->GetGameViewport() : nullptr;
	if (Screen && Viewport) Viewport->RemoveViewportWidgetContent(Screen.ToSharedRef());
	Screen.Reset();
	Super::EndPlay(EndPlayReason);
}

// ---------------------------------------------------------------------------
// Matches
// ---------------------------------------------------------------------------

void ADEDemoDirector::FindCourts()
{
	TArray<ADEScholaEnvironment*> Found;
	for (ADEScholaEnvironment* Env : TActorRange<ADEScholaEnvironment>(GetWorld()))
	{
		if (Env->GetMatchManager()) Found.Add(Env);
	}
	Found.Sort([](const ADEScholaEnvironment& A, const ADEScholaEnvironment& B) { return A.EnvironmentId < B.EnvironmentId; });
	if (Found.Num() < NumCourts) return;

	for (const ADEGymConnectorManager* Manager : TActorRange<ADEGymConnectorManager>(GetWorld()))
	{
		StepInterval = Manager->StepInterval;
	}
	for (int32 i = 0; i < NumCourts; ++i)
	{
		TMap<FString, FInteractionDefinition> Definitions;
		IMultiAgentScholaEnvironment::Execute_InitializeEnvironment(Found[i], Definitions);
		Courts.AddDefaulted_GetRef().Env = Found[i];
	}
	// Pairs step on different frames, so their queries do not pile up on one.
	for (int32 i = 0; i < NumPairs; ++i)
	{
		Pairs[i].NextIn = i * StepInterval / NumPairs;
	}
}

ADEMatchManager* ADEDemoDirector::GetCourt(int32 Env) const
{
	return Courts.IsValidIndex(Env) && Courts[Env].Env.IsValid() ? Courts[Env].Env->GetMatchManager() : nullptr;
}

void ADEDemoDirector::StartPair(int32 InPair)
{
	FPair& P = Pairs[InPair];
	// The environment ignores a second reset within a second.
	const double Now = FPlatformTime::Seconds();
	if (Now - P.StartedAt < 1.2) return;
	P.StartedAt = Now;
	P.NextIn = -1.f;

	const int32 Seed = 7300000 + P.Game * 100 + InPair;
	for (int32 Env = InPair * 2; Env < InPair * 2 + 2; ++Env)
	{
		FCourt& Court = Courts[Env];
		ADEScholaEnvironment* Object = Court.Env.Get();
		if (!Object) continue;
		TMap<FString, FString> Options;
		Options.Add(TEXT("EvalMode"), TEXT("1"));
		Options.Add(TEXT("PairId"), FString::Printf(TEXT("Demo|%s|%d"), IsFixedCourt(Env) ? TEXT("manual") : TEXT("dynamic"), InPair));
		Options.Add(TEXT("RolePhase"), FString::FromInt((P.Game + InPair) % 3));
		Options.Add(TEXT("OpponentTier"), FString::FromInt(Tier));

		TMap<FString, FInitialAgentState> Initial;
		IMultiAgentScholaEnvironment::Execute_SeedEnvironment(Object, Seed - SeedStride * Object->EnvironmentId);
		IMultiAgentScholaEnvironment::Execute_SetEnvironmentOptions(Object, Options);
		IMultiAgentScholaEnvironment::Execute_Reset(Object, Initial);
		Court.Observations = ReadObservations(Initial);
		Court.Since = 0.f;
		Court.bPlaying = Court.Observations.Num() > 0;
	}
	++P.Game;
	Sound->MatchStarted(InPair);
}

void ADEDemoDirector::StepCourt(int32 Index)
{
	FCourt& Court = Courts[Index];
	ADEScholaEnvironment* Env = Court.Env.Get();
	if (!Env) return;

	TMap<FString, FInstancedStruct> Actions;
	for (const TPair<FString, TArray<float>>& Agent : Court.Observations)
	{
		const int32 Class = FDEDemoPolicy::RoleOf(Agent.Value);
		if (Class == INDEX_NONE) continue;
		TArray<float> Weights;
		if (IsFixedCourt(Index))
		{
			Weights = FixedWeights[Class];
		}
		else
		{
			if (!Policy.Run(Class, Agent.Value, Weights)) continue;
			if (Dump)
			{
				int32 Stored = Class;
				*Dump << Stored;
				Dump->Serialize(const_cast<float*>(Agent.Value.GetData()), Agent.Value.Num() * sizeof(float));
				Dump->Serialize(Weights.GetData(), Weights.Num() * sizeof(float));
			}
		}
		Actions.Add(Agent.Key, FInstancedStruct::Make(FBoxPoint(Weights)));
	}

	TMap<FString, FAgentState> States;
	IMultiAgentScholaEnvironment::Execute_Step(Env, Actions, States);
	Court.Observations = ReadObservations(States);
	// Like the evaluator, stop stepping a match once it is over.
	Court.bPlaying = !Env->GetMatchManager()->HasMatchEnded();
}

void ADEDemoDirector::Restart()
{
	PlaySound(EDESound::Click);
	for (int32 i = 0; i < NumPairs; ++i)
	{
		if ((Mode == EDEDemoMode::Grid || i == Pair) && Courts.Num() == NumCourts) StartPair(i);
	}
}

void ADEDemoDirector::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);

	ADESpectatorController* Controller = GetController();
	if (Courts.IsEmpty()) FindCourts();
	if (!Screen && Controller && FApp::CanEverRender())
	{
		SAssignNew(Screen, SDEDemoScreen).Director(this).Controller(Controller);
		GetWorld()->GetGameViewport()->AddViewportWidgetContent(Screen.ToSharedRef(), 20);
		SetMode(EDEDemoMode::Menu);
	}

	if (!IsPaused() && Courts.Num() == NumCourts)
	{
		for (int32 i = 0; i < NumPairs; ++i)
		{
			if (Pairs[i].NextIn < 0.f) continue;
			Pairs[i].NextIn = FMath::Max(Pairs[i].NextIn - DeltaTime, 0.f);
			if (Pairs[i].NextIn <= 0.f) StartPair(i);
		}
		for (int32 i = 0; i < NumCourts; ++i)
		{
			// The connector's own throttle (ADEGymConnectorManager::Tick).
			FCourt& Court = Courts[i];
			if (!Court.bPlaying) continue;
			Court.Since += FMath::Min(DeltaTime, StepInterval);
			if (Court.Since < StepInterval) continue;
			Court.Since = 0.f;
			StepCourt(i);
			FPair& P = Pairs[i / 2];
			if (!Court.bPlaying && !Courts[i ^ 1].bPlaying && P.NextIn < 0.f) P.NextIn = ResultSeconds;
		}
		CandidateAge += DeltaTime;
		if (CandidateAge >= StepInterval)
		{
			CandidateAge = 0.f;
			UpdateCandidates();
		}
	}

	if (Mode == EDEDemoMode::Menu || Mode == EDEDemoMode::Results || Mode == EDEDemoMode::Help)
	{
		UpdateMenuCamera(DeltaTime);
	}
	if (Grid->IsOpen()) Grid->Update();
	Sound->Update();
	if (!TourFolder.IsEmpty()) RunTour(DeltaTime);
}

void ADEDemoDirector::UpdateCandidates()
{
	const ADESpectatorController* Controller = GetController();
	for (int32 Side = 0; Side < 2; ++Side)
	{
		FDEDemoCandidates& C = Candidates[Side];
		C.Places.Reset();
		C.Scores.Reset();
		C.Agent = nullptr;
		if (!bShowCandidates || !Controller) continue;

		ADEAgent* Agent = nullptr;
		if (Mode == EDEDemoMode::Compare && Controller->IsComparing())
		{
			Agent = Controller->GetCompareView()->GetAgent(Side);
		}
		else if (Mode == EDEDemoMode::Watch && Side == 0)
		{
			Agent = Controller->GetObservedCharacter() ? Controller->GetObservedCharacter() : Controller->GetSelectedAgent();
		}
		if (!IsValid(Agent) || !Agent->IsAlive() || !Agent->EQSExecutor) continue;

		TArray<FName> Names;
		TArray<float> Values;
		if (!Agent->EQSExecutor->ProbeAllItems(Agent->GetEQSWeights().ToArray(), C.Places, C.Scores, Names, Values)) continue;
		C.Agent = Agent;
		const float Low = FMath::Min(C.Scores);
		const float Range = FMath::Max(FMath::Max(C.Scores) - Low, UE_SMALL_NUMBER);
		for (float& Score : C.Scores) Score = (Score - Low) / Range;
	}
}

// ---------------------------------------------------------------------------
// Screens
// ---------------------------------------------------------------------------

void ADEDemoDirector::SetMode(EDEDemoMode NewMode)
{
	ADESpectatorController* Controller = GetController();
	if (!Controller) return;

	if (NewMode != Mode) PlaySound(NewMode == EDEDemoMode::Menu ? EDESound::Back : EDESound::Open);
	else if (Mode != EDEDemoMode::Menu) PlaySound(EDESound::Click);
	if (IsPaused()) UGameplayStatics::SetGamePaused(this, false);
	const bool bFromMenu = Mode != EDEDemoMode::Compare && Mode != EDEDemoMode::Grid && Mode != EDEDemoMode::Watch;
	while (Controller->CloseTop()) {}
	Grid->Close();
	Mode = NewMode;
	CandidateAge = StepInterval;

	if (ADESpectatorHUD* HUD = Cast<ADESpectatorHUD>(Controller->GetHUD()))
	{
		HUD->SetScreenVisible(Mode == EDEDemoMode::Compare || Mode == EDEDemoMode::Watch);
	}
	Controller->ResetIgnoreInputFlags();
	if (Mode == EDEDemoMode::Compare)
	{
		Controller->OpenCompare(GetCourt(Pair * 2));
	}
	else if (Mode == EDEDemoMode::Grid)
	{
		// Fixed weights in the upper row, the policy below, one pair per column.
		TArray<ADEMatchManager*> Order;
		for (int32 i = 0; i < NumCourts; ++i)
		{
			if (ADEMatchManager* Court = GetCourt((i % NumPairs) * 2 + i / NumPairs)) Order.Add(Court);
		}
		Grid->Open(Order);
	}
	if (Mode == EDEDemoMode::Watch)
	{
		if (bFromMenu)
		{
			// Start above the learned side of the pair, close enough to pick somebody.
			if (const ADEMatchManager* Court = GetCourt(Pair * 2 + 1))
			{
				const FVector Center = DECourts::CenterOf(Court);
				const FVector Eye = Center + FVector(2300, -900, 1500);
				if (APawn* Pawn = Controller->GetPawn()) Pawn->SetActorLocation(Eye);
				Controller->SetControlRotation((Center - Eye).Rotation());
			}
		}
	}
	else
	{
		Controller->SetIgnoreMoveInput(true);
		Controller->SetIgnoreLookInput(true);
	}
}

void ADEDemoDirector::Back()
{
	ADESpectatorController* Controller = GetController();
	if (Mode == EDEDemoMode::Menu || !Controller) return;
	if (Mode == EDEDemoMode::Watch && Controller->CloseTop())
	{
		PlaySound(EDESound::Back);
		return;
	}
	SetMode(EDEDemoMode::Menu);
}

void ADEDemoDirector::ShowPair(int32 NewPair)
{
	Pair = (NewPair % NumPairs + NumPairs) % NumPairs;
	SetMode(EDEDemoMode::Compare);
}

void ADEDemoDirector::UpdateMenuCamera(float DeltaTime)
{
	const ADEMatchManager* Court = GetCourt(1);
	ADESpectatorController* Controller = GetController();
	APawn* Pawn = Controller ? Controller->GetPawn() : nullptr;
	if (!Court || !Pawn) return;
	Orbit += DeltaTime * 2.f;
	const FVector Center = DECourts::CenterOf(Court);
	const FVector Eye = Center + FRotator(0, 150 + Orbit, 0).RotateVector(FVector(4300, 0, 0)) + FVector(0, 0, 2500);
	Pawn->SetActorLocation(Eye);
	Controller->SetControlRotation((Center - Eye).Rotation());
}

void ADEDemoDirector::TogglePause()
{
	UGameplayStatics::SetGamePaused(this, !IsPaused());
	PlaySound(IsPaused() ? EDESound::Off : EDESound::On);
}

bool ADEDemoDirector::IsPaused() const
{
	return GetWorld()->IsPaused();
}

void ADEDemoDirector::CycleSpeed()
{
	Speed = Speed == 1 ? 2 : 1;
	UGameplayStatics::SetGlobalTimeDilation(this, Speed);
	PlaySound(Speed > 1 ? EDESound::On : EDESound::Off);
}

void ADEDemoDirector::CycleTier()
{
	Tier = (Tier + 1) % 4;
	PlaySound(EDESound::Click);
}

void ADEDemoDirector::CycleQuality()
{
	Quality = (Quality + 1) % 3;
	PlaySound(EDESound::Click);
	if (UGameUserSettings* Settings = GEngine->GetGameUserSettings())
	{
		Settings->SetOverallScalabilityLevel(Quality);
		Settings->ApplySettings(false);
	}
}

void ADEDemoDirector::ToggleCandidates()
{
	bShowCandidates = !bShowCandidates;
	PlaySound(bShowCandidates ? EDESound::On : EDESound::Off);
}

void ADEDemoDirector::ToggleLanguage()
{
	bKorean = !bKorean;
	PlaySound(EDESound::Click);
}

void ADEDemoDirector::PlaySound(EDESound Which) const
{
	if (Sound) Sound->Play(Which);
}

void ADEDemoDirector::ToggleSound()
{
	Sound->Toggle();
}

bool ADEDemoDirector::IsSoundOn() const
{
	return Sound && Sound->IsOn();
}

// ---------------------------------------------------------------------------
// Weights
// ---------------------------------------------------------------------------

void ADEDemoDirector::ApplyFixedWeights()
{
	for (int32 Class = 0; Class < FDEDemoPolicy::NumRoles; ++Class)
	{
		if (Fixed == EDEFixedWeights::HandSet)
		{
			FixedWeights[Class] = UDEScriptedAIComponent::GetBaseWeights(static_cast<EDEClassType>(Class)).ToArray();
		}
		else if (Fixed == EDEFixedWeights::Mean)
		{
			FixedWeights[Class] = TArray<float>(MeanWeights[Class], FDEEQSWeightParameters::NumWeights);
		}
	}
}

void ADEDemoDirector::CycleFixedWeights()
{
	Fixed = Fixed == EDEFixedWeights::HandSet ? EDEFixedWeights::Mean : EDEFixedWeights::HandSet;
	ApplyFixedWeights();
	PlaySound(EDESound::Click);
}

void ADEDemoDirector::SetFixedWeight(int32 Class, int32 Index, float Value)
{
	if (Class < 0 || Class >= FDEDemoPolicy::NumRoles || !FixedWeights[Class].IsValidIndex(Index)) return;
	Fixed = EDEFixedWeights::Custom;
	Value = FMath::Clamp(Value, -1.f, 1.f);
	if (FixedWeights[Class][Index] != Value) PlaySound(EDESound::Tick);
	FixedWeights[Class][Index] = Value;
	// Shown at once; the next step sends it to the court.
	if (ADEMatchManager* Court = GetCourt(Pair * 2))
	{
		for (ADEAgent* Agent : Court->GetTeamAgents(1))
		{
			if (IsValid(Agent) && static_cast<int32>(Agent->GetCommandedClass()) == Class)
			{
				Agent->UpdateTacticalWeights(FDEEQSWeightParameters::FromArray(FixedWeights[Class]));
			}
		}
	}
}

// ---------------------------------------------------------------------------
// Check run
// ---------------------------------------------------------------------------

bool ADEDemoDirector::CheckInput(TFunctionRef<void(const FString&)> Report)
{
	using EAct = SDEDemoScreen::EAction;
	FSlateApplication& Slate = FSlateApplication::Get();
	auto Mouse = [&Slate](const FVector2f& From, const FVector2f& To)
	{
		const TSet<FKey> Down = { EKeys::LeftMouseButton };
		Slate.ProcessMouseButtonDownEvent(nullptr, FPointerEvent(0, FVector2D(From), FVector2D(From), Down, EKeys::LeftMouseButton, 0, FModifierKeysState()));
		if (From != To) Slate.ProcessMouseMoveEvent(FPointerEvent(0, FVector2D(To), FVector2D(From), Down, EKeys::Invalid, 0, FModifierKeysState()));
		Slate.ProcessMouseButtonUpEvent(FPointerEvent(0, FVector2D(To), FVector2D(To), TSet<FKey>(), EKeys::LeftMouseButton, 0, FModifierKeysState()));
	};
	auto Click = [this, Mouse](EAct Action, int32 Value = 0)
	{
		FVector2f At;
		if (Screen->Locate(Action, Value, FVector2f(0.5f, 0.5f), At)) Mouse(At, At);
	};
	auto Open = [Click](EDEDemoMode Page) { Click(EAct::Mode, static_cast<int32>(Page)); };
	auto Key = [&Slate](const FKey& Which)
	{
		Slate.ProcessKeyDownEvent(FKeyEvent(Which, FModifierKeysState(), 0, false, 0, 0));
		Slate.ProcessKeyUpEvent(FKeyEvent(Which, FModifierKeysState(), 0, false, 0, 0));
	};
	auto WeightOnScreen = [this]()
	{
		return FixedWeights[static_cast<int32>(GetController()->GetCompareView()->GetRole())][0];
	};
	struct FCheck { const TCHAR* Name; TFunction<void()> Act; TFunction<bool()> Passed; };
	const FCheck Checks[] = {
		{ TEXT("click split comparison"), [&] { Open(EDEDemoMode::Compare); }, [&] { return Mode == EDEDemoMode::Compare && GetController()->IsComparing(); } },
		{ TEXT("drag a weight bar"), [&] { FVector2f A, B; if (Screen->Locate(EAct::Slider, 0, { 0.5f, 0.5f }, A) && Screen->Locate(EAct::Slider, 0, { 0.25f, 0.5f }, B)) Mouse(A, B); },
			[&] { return Fixed == EDEFixedWeights::Custom && WeightOnScreen() < -0.4f && WeightOnScreen() > -0.6f; } },
		{ TEXT("G hand-set weights"), [&] { Key(EKeys::G); }, [&] { return Fixed == EDEFixedWeights::HandSet; } },
		{ TEXT("G average weights"), [&] { Key(EKeys::G); }, [&] { return Fixed == EDEFixedWeights::Mean; } },
		{ TEXT("click back to hand-set"), [&] { Click(EAct::Weights); }, [&] { return Fixed == EDEFixedWeights::HandSet; } },
		{ TEXT("P pause"), [&] { Key(EKeys::P); }, [&] { return IsPaused(); } },
		{ TEXT("P resume"), [&] { Key(EKeys::P); }, [&] { return !IsPaused(); } },
		{ TEXT("click pause"), [&] { Click(EAct::Pause); }, [&] { return IsPaused(); } },
		{ TEXT("click resume"), [&] { Click(EAct::Pause); }, [&] { return !IsPaused(); } },
		{ TEXT("F double speed"), [&] { Key(EKeys::F); }, [&] { return Speed == 2; } },
		{ TEXT("click normal speed"), [&] { Click(EAct::Speed); }, [&] { return Speed == 1; } },
		{ TEXT("E hide candidates"), [&] { Key(EKeys::E); }, [&] { return !bShowCandidates; } },
		{ TEXT("click show candidates"), [&] { Click(EAct::Candidates); }, [&] { return bShowCandidates; } },
		{ TEXT("N next pair"), [&] { Key(EKeys::N); }, [&] { return Pair == 1 && Mode == EDEDemoMode::Compare; } },
		{ TEXT("R restart"), [&] { CheckedGame = Pairs[1].Game; Key(EKeys::R); }, [&] { return Pairs[1].Game == CheckedGame + 1 && Pairs[0].Game == 1; } },
		{ TEXT("Tab to free camera"), [&] { Key(EKeys::Tab); }, [&] { return Mode == EDEDemoMode::Watch; } },
		{ TEXT("Tab to comparison"), [&] { Key(EKeys::Tab); }, [&] { return Mode == EDEDemoMode::Compare; } },
		{ TEXT("Esc to menu"), [&] { Key(EKeys::Escape); }, [&] { return Mode == EDEDemoMode::Menu; } },
		{ TEXT("Esc stays on menu"), [&] { Key(EKeys::Escape); }, [&] { return Mode == EDEDemoMode::Menu; } },
		{ TEXT("click eight environments"), [&] { Open(EDEDemoMode::Grid); }, [&] { return Mode == EDEDemoMode::Grid && Grid->IsOpen(); } },
		{ TEXT("click a court"), [&] { Click(EAct::Pair, 2); }, [&] { return Mode == EDEDemoMode::Compare && Pair == 2; } },
		{ TEXT("click menu"), [&] { Open(EDEDemoMode::Menu); }, [&] { return Mode == EDEDemoMode::Menu; } },
		{ TEXT("click free camera"), [&] { Open(EDEDemoMode::Watch); }, [&] { return Mode == EDEDemoMode::Watch; } },
		{ TEXT("1 selects an NPC in third person"), [&] { Key(EKeys::One); }, [&] { return GetController()->GetObservedCharacter() != nullptr; } },
		{ TEXT("Esc leaves third person"), [&] { Key(EKeys::Escape); }, [&] { return Mode == EDEDemoMode::Watch && !GetController()->GetObservedCharacter(); } },
		{ TEXT("click menu from free camera"), [&] { Open(EDEDemoMode::Menu); }, [&] { return Mode == EDEDemoMode::Menu; } },
		{ TEXT("click results"), [&] { Open(EDEDemoMode::Results); }, [&] { return Mode == EDEDemoMode::Results; } },
		{ TEXT("Esc from results"), [&] { Key(EKeys::Escape); }, [&] { return Mode == EDEDemoMode::Menu; } },
		{ TEXT("click controls"), [&] { Open(EDEDemoMode::Help); }, [&] { return Mode == EDEDemoMode::Help; } },
		{ TEXT("click back to menu"), [&] { Open(EDEDemoMode::Menu); }, [&] { return Mode == EDEDemoMode::Menu; } },
		{ TEXT("click difficulty"), [&] { Click(EAct::Tier); }, [&] { return Tier == 0; } },
		{ TEXT("click sound off"), [&] { Click(EAct::Sound); }, [&] { return !IsSoundOn(); } },
		{ TEXT("M sound on"), [&] { Key(EKeys::M); }, [&] { return IsSoundOn(); } },
		{ TEXT("click language"), [&] { CheckedGame = bKorean; Click(EAct::Language); }, [&] { return bKorean != static_cast<bool>(CheckedGame); } },
		{ TEXT("click language back"), [&] { Click(EAct::Language); }, [&] { return bKorean == static_cast<bool>(CheckedGame); } } };

	const double Now = FPlatformTime::Seconds();
	if (CheckStep >= static_cast<int32>(UE_ARRAY_COUNT(Checks)))
	{
		Tier = 3;
		Pair = 0;
		Report(FString::Printf(TEXT("input: %d of %d passed"), ChecksPassed, CheckStep));
		return true;
	}
	if (!bCheckActed)
	{
		// StartPair waits out the environment's own reset limit.
		if (Now - CheckedAt < 0.3) return false;
		if (CheckStep == 0) Slate.SetAllUserFocusToGameViewport();
		Checks[CheckStep].Act();
		bCheckActed = true;
		CheckedAt = Now;
		return false;
	}
	const bool bPassed = Checks[CheckStep].Passed();
	if (!bPassed && Now - CheckedAt < 1.5) return false;
	if (!bPassed) Report(FString::Printf(TEXT("input FAILED: %s"), Checks[CheckStep].Name));
	ChecksPassed += bPassed;
	bCheckActed = false;
	CheckedAt = Now;
	++CheckStep;
	return false;
}

void ADEDemoDirector::RunTour(float DeltaTime)
{
	const double Now = FPlatformTime::Seconds();
	auto Report = [this, Now](const FString& Line)
	{
		FFileHelper::SaveStringToFile(FString::Printf(TEXT("%.1f\t%s\n"), Now - TourStart, *Line), *(TourFolder / TEXT("tour.txt")),
			FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM, &IFileManager::Get(), FILEWRITE_Append);
	};
	struct FStop { EDEDemoMode Mode; float Seconds; const TCHAR* Name; };
	static const FStop Stops[] = {
		{ EDEDemoMode::Menu, 12.f, TEXT("1-menu") },
		{ EDEDemoMode::Compare, 40.f, TEXT("2-compare") },
		{ EDEDemoMode::Grid, 40.f, TEXT("3-grid") },
		{ EDEDemoMode::Watch, 12.f, TEXT("4-watch") },
		{ EDEDemoMode::Results, 5.f, TEXT("5-results") },
		{ EDEDemoMode::Help, 5.f, TEXT("6-help") },
		// Last: every match played to its end, on screen, and the next set started.
		{ EDEDemoMode::Grid, 330.f, TEXT("7-end") } };
	if (Courts.Num() != NumCourts || !Screen) return;

	for (int32 Env = 0; Env < NumCourts; ++Env)
	{
		if (Pairs[Env / 2].NextIn != ResultSeconds) continue;
		const ADEMatchManager* Court = GetCourt(Env);
		Report(FString::Printf(TEXT("court %d %s game %d ended by %s, blue %d red %d, %.0f s"), Env,
			IsFixedCourt(Env) ? TEXT("fixed") : TEXT("dynamic"), Pairs[Env / 2].Game, *Court->GetMatchEndReason(),
			Court->GetFinalTeamScore(1), Court->GetFinalTeamScore(0), Court->GetFinalMatchTime()));
	}

	if (!bInputChecked)
	{
		// A few seconds first, so that every pair has started and may be restarted.
		if (Now - TourStart > 4.0) bInputChecked = CheckInput(Report);
		return;
	}

	++TourFrames;
	if (TourMark == 0.0)
	{
		if (TourStep >= static_cast<int32>(UE_ARRAY_COUNT(Stops)))
		{
			for (int32 i = 0; i < static_cast<int32>(EDESound::Num); ++i)
			{
				const EDESound Which = static_cast<EDESound>(i);
				Report(FString::Printf(TEXT("sound %s played %d"), UDEDemoSound::NameOf(Which), Sound->GetCount(Which)));
			}
			Report(TEXT("DONE"));
			TourFolder.Reset();
			UKismetSystemLibrary::QuitGame(this, nullptr, EQuitPreference::Quit, false);
			return;
		}
		const bool bLastStop = TourStep == UE_ARRAY_COUNT(Stops) - 1;
		if (TourStep == 0) Report(FString::Printf(TEXT("policy ready %d, step %.3f s, quality %d"), Policy.IsReady(), StepInterval, Quality));
		SetMode(Stops[TourStep].Mode);
		if (TourStep == 3)
		{
			if (const ADEMatchManager* Court = GetCourt(Pair * 2 + 1)) GetController()->ViewAgent(Court->GetTeamAgents(1)[0]);
		}
		// What the visitor would hear, next to the picture. The last stop only waits for the matches to end.
		if (!bLastStop) UAudioMixerBlueprintLibrary::StartRecordingOutput(this, Stops[TourStep].Seconds);
		TourMark = Now;
		TourFrames = 0;
		return;
	}

	const FStop& Stop = Stops[TourStep];
	const bool bLast = TourStep == UE_ARRAY_COUNT(Stops) - 1;
	bool bAllReplayed = true;
	for (int32 i = 0; i < NumPairs; ++i)
	{
		bAllReplayed &= Pairs[i].Game >= 2;
	}
	if (Now - TourMark < Stop.Seconds && !(bLast && bAllReplayed)) return;

	Report(FString::Printf(TEXT("%s: %.1f fps over %.0f s"), Stop.Name, TourFrames / (Now - TourMark), Now - TourMark));
	if (bLast) Report(bAllReplayed ? TEXT("every pair finished and started again") : TEXT("NOT every pair finished"));
	if (!bLast) UAudioMixerBlueprintLibrary::StopRecordingOutput(this, EAudioRecordingExportType::WavFile, Stop.Name, FPaths::ConvertRelativePathToFull(TourFolder));
	FScreenshotRequest::RequestScreenshot(TourFolder / Stop.Name + TEXT(".png"), true, false);
	++TourStep;
	TourMark = 0.0;
	// The picture is taken at the end of this frame, before the next stop opens.
}

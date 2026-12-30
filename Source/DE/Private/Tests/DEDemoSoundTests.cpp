// Copyright Epic Games, Inc. All Rights Reserved.

#include "Misc/AutomationTest.h"
#include "../Demo/DEDemoSound.h"
#include "Sound/SoundWave.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDEDemoSoundTest, "DE.Demo.Sound",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::EngineFilter)

bool FDEDemoSoundTest::RunTest(const FString& Parameters)
{
	const UDEDemoSound* Sounds = GetDefault<UDEDemoSound>();
	for (int32 i = 0; i < static_cast<int32>(EDESound::Num); ++i)
	{
		const EDESound Which = static_cast<EDESound>(i);
		const TCHAR* Name = UDEDemoSound::NameOf(Which);
		const USoundWave* Wave = Sounds->GetWave(Which);
		if (!TestNotNull(FString::Printf(TEXT("%s is imported"), Name), Wave)) continue;
		TestEqual(FString::Printf(TEXT("%s is the wave of that name"), Name), Wave->GetName(), FString(TEXT("SW_")) + Name);
		TestEqual(FString::Printf(TEXT("%s loops only if it is the ambience"), Name), static_cast<bool>(Wave->bLooping), Which == EDESound::Ambience);
		// Placed in the world, so the engine pans one channel.
		if (Which >= EDESound::FireStrike && Which <= EDESound::Step3) TestEqual(FString::Printf(TEXT("%s is mono"), Name), Wave->NumChannels, 1);
	}
	return true;
}

#endif

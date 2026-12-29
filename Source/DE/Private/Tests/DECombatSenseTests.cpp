#include "AI/EQS/DECombatSense.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDECombatSenseTest, "DE.Combat.Sense",
	EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter)

bool FDECombatSenseTest::RunTest(const FString&)
{
	using DECombatSense::ScorePlace;
	constexpr float Range = 1000.f;
	TestTrue(TEXT("In range, a clear shot beats a wall"), ScorePlace(800.f, 800.f, Range, true) > ScorePlace(800.f, 800.f, Range, false));
	TestEqual(TEXT("One step closer from far away earns full reach"), ScorePlace(2000.f, 2500.f, Range, false), 0.5f);
	TestEqual(TEXT("One step further away earns none"), ScorePlace(3000.f, 2500.f, Range, false), 0.f);
	TestTrue(TEXT("Beyond range a clear line does not count"), ScorePlace(1500.f, 1500.f, Range, true) == ScorePlace(1500.f, 1500.f, Range, false));
	TestTrue(TEXT("In range, coming closer earns nothing more"), ScorePlace(500.f, 800.f, Range, true) == ScorePlace(800.f, 800.f, Range, true));
	return true;
}

#endif

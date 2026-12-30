#include "AI/EQS/DEStableMovement.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDEStableMovementTest, "DE.Movement.Stable",
	EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter)

bool FDEStableMovementTest::RunTest(const FString&)
{
	using namespace DEStableMovement;
	const FVector Here(0, 0, 90), East(500, 0, 0), West(-500, 0, 0), Near(100, 0, 0);
	const TArray<FVector> Places = { FVector::ZeroVector, East, West, Near };
	const TOptional<FVector> Standing;
	int32 Place;

	const TArray<FVector> Nowhere, BeenNear = { Near };
	TestTrue(TEXT("Does not step back for a slightly better place"),
		Choose(Places, { 0.9f, 0.2f, 0.f, 1.f }, Here, Standing, BeenNear, Place) == EDecision::Hold);
	TestTrue(TEXT("Takes a slightly better place it has not been to"),
		Choose(Places, { 0.9f, 0.2f, 0.f, 1.f }, Here, Standing, Nowhere, Place) == EDecision::Go && Place == 3);
	TestTrue(TEXT("Steps back for a clearly better place"),
		Choose(Places, { 0.5f, 0.2f, 0.f, 1.f }, Here, Standing, BeenNear, Place) == EDecision::Go && Place == 3);
	TestTrue(TEXT("Prefers a long step that is about as good"),
		Choose(Places, { 0.8f, 0.95f, 0.f, 1.f }, Here, Standing, Nowhere, Place) == EDecision::Go && Place == 1);
	TestTrue(TEXT("Stands still in the best place"),
		Choose(Places, { 1.f, 0.f, 0.2f, 0.9f }, Here, Standing, Nowhere, Place) == EDecision::Hold);
	TestTrue(TEXT("Keeps walking when the opposite place is only slightly better"),
		Choose(Places, { 0.f, 0.9f, 1.f, 0.f }, Here, East, Nowhere, Place) == EDecision::Keep);
	TestTrue(TEXT("Turns round for a clearly better place"),
		Choose(Places, { 0.4f, 0.f, 1.f, 0.3f }, Here, East, Nowhere, Place) == EDecision::Go && Place == 2);
	TestTrue(TEXT("Leaves a place the query filtered out"),
		Choose({ East, West }, { 0.f, 0.01f }, Here, Standing, { West }, Place) == EDecision::Go && Place == 1);
	return true;
}

#endif

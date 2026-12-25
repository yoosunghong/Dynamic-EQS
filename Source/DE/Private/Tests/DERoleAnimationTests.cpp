#include "Animation/DERoleAnimInstance.h"
#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Data/DEAbilityData.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Tests/AutomationCommon.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDEMovingAttackTest, "DE.Animation.MovingAttack",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FDEMovingAttackTest::RunTest(const FString& Parameters)
{
	FTestWorldWrapper World;
	if (!World.CreateTestWorld(EWorldType::Game))
	{
		World.ForwardErrorMessages(this);
		return false;
	}
	ACharacter* Pawn = World.GetTestWorld()->SpawnActor<ACharacter>();
	if (!TestNotNull(TEXT("Test character"), Pawn)) return false;
	USkeletalMeshComponent* Mesh = Pawn->GetMesh();
	Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;

	for (const TCHAR* Role : { TEXT("Strike"), TEXT("Vanguard") })
	{
		const FString Path = FString::Printf(TEXT("/Game/Game/Data/Classes/DA_Blue_%s.DA_Blue_%s"), Role, Role);
		const UDEClassData* Data = LoadObject<UDEClassData>(nullptr, *Path);
		if (!TestNotNull(Path, Data) || !TestNotNull(TEXT("Ability"), Data->AbilityDataOverride.Get())
			|| !TestNotNull(TEXT("Attack"), Data->Anims.Attack.Get())) return false;
		Mesh->SetSkeletalMesh(Data->SkeletalMesh);
		Mesh->SetAnimInstanceClass(UDERoleAnimInstance::StaticClass());
		UDERoleAnimInstance* Anim = Cast<UDERoleAnimInstance>(Mesh->GetAnimInstance());
		if (!TestNotNull(TEXT("Role animation"), Anim)) return false;

		constexpr float Step = 1.f / 60.f;
		const float Speed = Data->AbilityDataOverride->AttackConfig.Speed;
		if (!TestTrue(TEXT("Positive fire rate"), Speed > 0.f)) return false;
		const float Interval = 1.f / Speed;
		const int32 Period = FMath::CeilToInt(Interval / Step);
		auto TickPose = [&]()
		{
			Mesh->TickAnimation(Step, false);
			Mesh->RefreshBoneTransforms();
		};
		auto Bone = [Mesh](FName Name) { return Mesh->GetSocketTransform(Name, RTS_Component).GetLocation(); };
		// Cancel the vertical bounce of the stride when measuring the weapon.
		auto Muzzle = [&]() { return Bone(TEXT("Muzzle_01")) - Bone(TEXT("spine_01")); };
		TArray<FVector> Feet;
		FVector Rest = FVector::ZeroVector;
		double MaxRestart = 0, MaxKick = 0, FootError = 0, Stride = 0;
		for (bool bFire : { false, true })
		{
			Anim->SetRoleAnims(Data->Anims);
			FVector Start = FVector::ZeroVector;
			for (int32 Frame = 0; Frame < 120; ++Frame)
			{
				Pawn->GetCharacterMovement()->Velocity = Frame < 20 || Frame >= 100 ? FVector::ZeroVector :
					(Frame < 60 ? FVector(400, 0, 0) : FVector(0, -400, 0));
				const bool bShot = bFire && Frame % Period == 0;
				const FVector Before = Muzzle();
				if (bShot) Anim->PlayAttack(Interval);
				TickPose();
				if (!bFire)
				{
					Feet.Add(Bone(TEXT("foot_l")));
					if (Frame >= 40 && Frame < 60) Stride = FMath::Max(Stride, FVector::Dist(Feet[40], Feet[Frame]));
					continue;
				}
				FootError = FMath::Max(FootError, FVector::Dist(Feet[Frame], Bone(TEXT("foot_l"))));
				if (bShot)
				{
					Start = Muzzle();
					if (Frame >= 30) MaxRestart = FMath::Max(MaxRestart, FVector::Dist(Before, Start));
				}
				if (Frame >= 35 && Frame < 100 && Frame % Period == 3)
				{
					MaxKick = FMath::Max(MaxKick, FVector::Dist(Start, Muzzle()));
				}
			}
			for (int32 Frame = 0; Frame < 120; ++Frame) TickPose();
			if (!bFire) Rest = Muzzle();
		}
		AddInfo(FString::Printf(TEXT("%s interval %.3fs clip %.3fs restart %.3fcm kick %.3fcm foot error %.3fcm"),
			Role, Interval, Data->Anims.Attack->GetPlayLength(), MaxRestart, MaxKick, FootError));
		TestTrue(TEXT("Foot follows the same stride while firing"), Stride > 10.0 && FootError < 0.01);
		TestTrue(TEXT("Successive shots do not snap back to aim"), MaxRestart < 1.0);
		TestTrue(TEXT("Visible recoil while moving"), MaxKick > 1.0);
		TestTrue(TEXT("Return to idle after the last shot"), Muzzle().Equals(Rest, 0.01));

		// Repeated hits in the middle of a strafe must not restart the flinch mid-pose.
		Pawn->GetCharacterMovement()->Velocity = FVector(0, 400, 0);
		Anim->PlayAttack(Interval);
		for (int32 Frame = 0; Frame < 40; ++Frame) TickPose();
		Anim->PlayHit();
		for (int32 Frame = 0; Frame < 12; ++Frame) TickPose();
		const FVector BeforeHit = Muzzle();
		Anim->PlayHit();
		TickPose();
		TestTrue(TEXT("No weapon snap on repeated hits"), FVector::Dist(BeforeHit, Muzzle()) < 3.0);

		// Skyreach capture point: ~15 cm of movement followed by five stationary frames.
		constexpr float Shuffle[] = { 68.f, 136.f, 205.f, 51.f, 0.f, 0.f, 0.f, 0.f, 0.f };
		Anim->SetRoleAnims(Data->Anims);
		double MaxFootStep = 0;
		for (int32 Frame = 0; Frame < 90; ++Frame)
		{
			Pawn->GetCharacterMovement()->Velocity = FVector(0, Shuffle[Frame % UE_ARRAY_COUNT(Shuffle)], 0);
			if (Frame % FMath::CeilToInt(Interval * 30.f) == 0) Anim->PlayAttack(Interval);
			const FVector Previous = Bone(TEXT("foot_l"));
			Mesh->TickAnimation(1.f / 30.f, false);
			Mesh->RefreshBoneTransforms();
			if (Frame >= 9) MaxFootStep = FMath::Max(MaxFootStep, FVector::Dist(Previous, Bone(TEXT("foot_l"))));
		}
		AddInfo(FString::Printf(TEXT("%s shuffle max foot travel %.2f cm/frame"), Role, MaxFootStep));
		TestTrue(TEXT("Short shuffles do not cause a full stride"), MaxFootStep < 10.0);
	}
	return true;
}
#endif

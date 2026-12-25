#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/DESupportAnimInstance.h"
#include "Data/DEClassData.h"
#include "DERoleAnimInstance.generated.h"

/** Everything the worker thread needs for one evaluation. */
struct FDERoleAnimState
{
	TObjectPtr<const UAnimSequence> Idle = nullptr;
	TObjectPtr<const UAnimSequence> Run[4] = { nullptr, nullptr, nullptr, nullptr };   // F, B, L, R
	TObjectPtr<const UAnimSequence> Upper = nullptr;                                   // attack or heal
	TObjectPtr<const UAnimSequence> Hit = nullptr;

	float RunWeight[4] = { 1.0f, 0.0f, 0.0f, 0.0f };
	float IdleTime = 0.0f;
	float RunPhase = 0.0f;
	float MoveAlpha = 0.0f;
	float UpperTime = 0.0f;
	float UpperAlpha = 0.0f;
	float HitTime = 0.0f;
	float HitAlpha = 0.0f;
};

struct FDERoleAnimInstanceProxy : public FAnimInstanceProxy
{
	FDERoleAnimInstanceProxy() = default;
	explicit FDERoleAnimInstanceProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}

	virtual bool Evaluate(FPoseContext& Output) override;

	FDERoleAnimState State;

private:
	enum class EPart : uint8 { Lower, Pelvis, UpperRoot, Torso, Arm, Cloth };
	void CacheParts(const FBoneContainer& Bones);

	TArray<EPart> Parts;
	uint16 PartsSerial = 0;
};

/**
 * UDERoleAnimInstance - code-driven animation for the three role characters.
 *
 * Idle and a phase-matched four-way run fill the body. Attack and heal replace the
 * upper body in mesh space, so the weapon keeps pointing forward while the legs run.
 * A hit is added on top and never interrupts either. Clips come from UDEClassData::Anims.
 */
UCLASS(Transient, NotBlueprintable)
class DE_API UDERoleAnimInstance : public UDESupportAnimInstance
{
	GENERATED_BODY()

public:
	void SetRoleAnims(const FDERoleAnimSet& InAnims);

	/** Keep aiming through the weapon cooldown and brief gaps between shots. */
	void PlayAttack(float ShotInterval);

	/** Let an active flinch recover before accepting another. */
	void PlayHit();

	virtual void NativeUpdateAnimation(float DeltaSeconds) override;

protected:
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FDERoleAnimInstanceProxy(this); }

private:
	UPROPERTY(Transient)
	FDERoleAnimSet Anims;

	FDERoleAnimState State;
	float GaitSpeed = 0.0f;
	float TimeSinceAttack = 0.0f;
	float AimHoldTime = 0.0f;
	float RecoilRate = 1.0f;
	float UpperBlend = 0.0f;
	bool bHitActive = false;
};

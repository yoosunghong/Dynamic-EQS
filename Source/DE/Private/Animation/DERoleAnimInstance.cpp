#include "Animation/DERoleAnimInstance.h"

#include "Animation/AnimNodeBase.h"
#include "Animation/AnimSequence.h"
#include "GameFramework/Pawn.h"

namespace
{
	constexpr float MoveBlendSpeed = 9.0f;
	constexpr float FullRunSpeed = 180.0f;      // cm/s at which idle is fully faded out
	constexpr float MinAimHold = 1.15f;
	constexpr float AimGrace = 0.35f;
	constexpr float RaiseTime = 0.15f;
	constexpr float LowerTime = 0.35f;
	constexpr float AimingFlinchScale = 0.2f;

	void Sample(const UAnimSequence* Sequence, float Time, FPoseContext& Out)
	{
		if (!Sequence)
		{
			Out.ResetToRefPose();
			return;
		}
		FAnimationPoseData Data(Out);
		Sequence->GetAnimationPose(Data, FAnimExtractContext(static_cast<double>(Time), false));
	}

	FQuat MeshRotation(const FCompactPose& Pose, FCompactPoseBoneIndex Bone)
	{
		FQuat Rotation = FQuat::Identity;
		for (; Bone.IsValid(); Bone = Pose.GetParentBoneIndex(Bone))
		{
			Rotation = Pose[Bone].GetRotation() * Rotation;
		}
		return Rotation;
	}
}

void FDERoleAnimInstanceProxy::CacheParts(const FBoneContainer& Bones)
{
	if (PartsSerial == Bones.GetSerialNumber() && Parts.Num() == Bones.GetCompactPoseNumBones())
	{
		return;
	}
	PartsSerial = Bones.GetSerialNumber();
	Parts.Init(EPart::Lower, Bones.GetCompactPoseNumBones());

	const FReferenceSkeleton& Ref = Bones.GetReferenceSkeleton();
	for (int32 i = 0; i < Parts.Num(); ++i)
	{
		const FCompactPoseBoneIndex Bone(i);
		const FCompactPoseBoneIndex Parent = Bones.GetParentBoneIndex(Bone);
		const EPart ParentPart = Parent.IsValid() ? Parts[Parent.GetInt()] : EPart::Lower;
		const FString Name = Ref.GetBoneName(Bones.MakeMeshPoseIndex(Bone).GetInt()).ToString();

		if (Name == TEXT("pelvis"))                                              { Parts[i] = EPart::Pelvis; }
		else if (Name == TEXT("spine_01"))                                       { Parts[i] = EPart::UpperRoot; }
		else if (Name.StartsWith(TEXT("cloak")) || Name.StartsWith(TEXT("tail"))) { Parts[i] = EPart::Cloth; }
		else if (Name.StartsWith(TEXT("clavicle")))                              { Parts[i] = EPart::Arm; }
		else if (ParentPart == EPart::UpperRoot)                                 { Parts[i] = EPart::Torso; }
		else if (ParentPart != EPart::Pelvis)                                    { Parts[i] = ParentPart; }
	}
}

bool FDERoleAnimInstanceProxy::Evaluate(FPoseContext& Output)
{
	const FBoneContainer& Bones = Output.Pose.GetBoneContainer();
	CacheParts(Bones);

	// Idle and run
	Sample(State.Idle, State.IdleTime, Output);
	if (State.MoveAlpha > KINDA_SMALL_NUMBER)
	{
		FPoseContext Run(Output), Direction(Output);
		float Total = 0.0f;
		for (int32 d = 0; d < 4; ++d)
		{
			if (State.RunWeight[d] <= KINDA_SMALL_NUMBER || !State.Run[d])
			{
				continue;
			}
			Total += State.RunWeight[d];
			FPoseContext& Target = Total == State.RunWeight[d] ? Run : Direction;
			Sample(State.Run[d], State.RunPhase * State.Run[d]->GetPlayLength(), Target);
			if (&Target == &Direction)
			{
				for (const FCompactPoseBoneIndex Bone : Run.Pose.ForEachBoneIndex())
				{
					Run.Pose[Bone].BlendWith(Direction.Pose[Bone], State.RunWeight[d] / Total);
				}
			}
		}
		if (Total > 0.0f)
		{
			for (const FCompactPoseBoneIndex Bone : Output.Pose.ForEachBoneIndex())
			{
				Output.Pose[Bone].BlendWith(Run.Pose[Bone], State.MoveAlpha);
			}
		}
	}

	// Attack or heal on the upper body. Cloth keeps following the locomotion.
	if (State.Upper && State.UpperAlpha > KINDA_SMALL_NUMBER)
	{
		FPoseContext Upper(Output);
		Sample(State.Upper, State.UpperTime, Upper);
		for (const FCompactPoseBoneIndex Bone : Output.Pose.ForEachBoneIndex())
		{
			const EPart Part = Parts[Bone.GetInt()];
			if (Part == EPart::UpperRoot)
			{
				const FCompactPoseBoneIndex Parent = Output.Pose.GetParentBoneIndex(Bone);
				const FQuat ToBase = MeshRotation(Output.Pose, Parent).Inverse() * MeshRotation(Upper.Pose, Parent);
				Upper.Pose[Bone].SetRotation((ToBase * Upper.Pose[Bone].GetRotation()).GetNormalized());
			}
			if (Part == EPart::UpperRoot || Part == EPart::Torso || Part == EPart::Arm)
			{
				Output.Pose[Bone].BlendWith(Upper.Pose[Bone], State.UpperAlpha);
			}
		}
	}

	// Hit, relative to its own first frame. The torso always flinches; limbs join in only
	// while standing, where they start from the pose the clip was authored on. The arms
	// ride on the chest otherwise, which keeps both hands on the weapon.
	if (State.Hit && State.HitAlpha > KINDA_SMALL_NUMBER)
	{
		FPoseContext Start(Output), Now(Output);
		Sample(State.Hit, 0.0f, Start);
		Sample(State.Hit, State.HitTime, Now);
		const float Standing = 1.0f - State.MoveAlpha;
		for (const FCompactPoseBoneIndex Bone : Output.Pose.ForEachBoneIndex())
		{
			const EPart Part = Parts[Bone.GetInt()];
			float Weight = State.HitAlpha;
			if (Part == EPart::Arm)
			{
				Weight *= Standing * (1.0f - State.UpperAlpha);
			}
			else if (Part != EPart::UpperRoot && Part != EPart::Torso)
			{
				Weight *= Standing;
			}
			if (Weight <= KINDA_SMALL_NUMBER)
			{
				continue;
			}
			FTransform& Pose = Output.Pose[Bone];
			const FQuat Delta = Now.Pose[Bone].GetRotation() * Start.Pose[Bone].GetRotation().Inverse();
			Pose.SetRotation((FQuat::Slerp(FQuat::Identity, Delta, Weight) * Pose.GetRotation()).GetNormalized());
			Pose.AddToTranslation((Now.Pose[Bone].GetTranslation() - Start.Pose[Bone].GetTranslation()) * Weight);
		}
	}

	Output.Pose.NormalizeRotations();
	return true;
}

void UDERoleAnimInstance::SetRoleAnims(const FDERoleAnimSet& InAnims)
{
	Anims = InAnims;
	State = FDERoleAnimState();
	State.Idle = Anims.Idle;
	State.Run[0] = Anims.RunForward;
	State.Run[1] = Anims.RunBackward;
	State.Run[2] = Anims.RunLeft;
	State.Run[3] = Anims.RunRight;
	State.Hit = Anims.Hit;
	GaitSpeed = 0.0f;
	// Neighbouring agents should not breathe in step.
	if (Anims.Idle)
	{
		State.IdleTime = FMath::Fmod(GetTypeHash(GetOwningActor()) % 1000 * 0.01f, Anims.Idle->GetPlayLength());
	}
	TimeSinceAttack = 0.0f;
	AimHoldTime = 0.0f;
	UpperBlend = 0.0f;
	bHitActive = false;
}

void UDERoleAnimInstance::PlayAttack(float ShotInterval)
{
	// Only restart the recoil clock. Preserve the current aim blend and stride.
	TimeSinceAttack = 0.0f;
	AimHoldTime = FMath::Max(MinAimHold, ShotInterval + AimGrace);
	// The first and last frames are both the aim pose. Fit the return between fast shots.
	RecoilRate = Anims.Attack && ShotInterval > 0.0f
		? FMath::Max(1.0f, Anims.Attack->GetPlayLength() / ShotInterval) : 1.0f;
}

void UDERoleAnimInstance::PlayHit()
{
	if (Anims.Hit && !bHitActive)
	{
		bHitActive = true;
		State.HitTime = 0.0f;
	}
}

void UDERoleAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);

	// Locomotion
	FVector Velocity = FVector::ZeroVector;
	if (const APawn* Pawn = TryGetPawnOwner())
	{
		Velocity = Pawn->GetActorTransform().InverseTransformVectorNoScale(Pawn->GetVelocity());
	}
	const float Speed = Velocity.Size2D();
	const float MoveBlend = 1.0f - FMath::Exp(-MoveBlendSpeed * DeltaSeconds);
	// Near a capture point the pawn can accelerate and brake several times per stride.
	// Filter the speed before blending so a short shuffle doesn't trigger a full run step.
	// Respond promptly to starts and stops at running speed.
	const float SpeedBlend = FMath::Lerp(MoveBlend, 1.0f,
		FMath::SmoothStep(FullRunSpeed, FullRunSpeed * 2.0f, FMath::Max(GaitSpeed, Speed)));
	GaitSpeed = FMath::Lerp(GaitSpeed, Speed, SpeedBlend);
	State.MoveAlpha = FMath::Lerp(State.MoveAlpha, FMath::Min(GaitSpeed / FullRunSpeed, 1.0f), MoveBlend);
	if (Speed > 10.0f)
	{
		const FVector Dir = Velocity.GetSafeNormal2D();
		const float Want[4] = { FMath::Max(Dir.X, 0.0f), FMath::Max(-Dir.X, 0.0f), FMath::Max(-Dir.Y, 0.0f), FMath::Max(Dir.Y, 0.0f) };
		float Sum = 0.0f;
		for (int32 d = 0; d < 4; ++d)
		{
			State.RunWeight[d] = FMath::Lerp(State.RunWeight[d], FMath::Square(Want[d]), MoveBlend);
			Sum += State.RunWeight[d];
		}
		for (float& Weight : State.RunWeight)
		{
			Weight /= FMath::Max(Sum, KINDA_SMALL_NUMBER);
		}
	}
	if (Anims.RunForward && Anims.RunForward->GetPlayLength() > 0.0f)
	{
		const float Rate = FMath::Clamp(GaitSpeed / FMath::Max(Anims.RunSpeed, 1.0f), 0.5f, 1.45f);
		State.RunPhase = FMath::Frac(State.RunPhase + DeltaSeconds * Rate / Anims.RunForward->GetPlayLength());
	}
	if (Anims.Idle && Anims.Idle->GetPlayLength() > 0.0f)
	{
		State.IdleTime = FMath::Fmod(State.IdleTime + DeltaSeconds, Anims.Idle->GetPlayLength());
	}

	// Upper body: heal channel first, then the aim pose around recent shots.
	const bool bHeal = bIsHealChanneling && Anims.Heal;
	const bool bAttack = !bHeal && Anims.Attack && TimeSinceAttack < AimHoldTime;
	if (bHeal)
	{
		State.UpperTime = State.Upper == Anims.Heal ? FMath::Fmod(State.UpperTime + DeltaSeconds, Anims.Heal->GetPlayLength()) : 0.0f;
		State.Upper = Anims.Heal;
	}
	else if (bAttack)
	{
		State.UpperTime = FMath::Min(TimeSinceAttack * RecoilRate, Anims.Attack->GetPlayLength());
		State.Upper = Anims.Attack;
	}
	// Ease in and out without dropping the weapon when locomotion changes underneath.
	UpperBlend = FMath::Clamp(UpperBlend + (bHeal || bAttack ? DeltaSeconds / RaiseTime : -DeltaSeconds / LowerTime), 0.0f, 1.0f);
	State.UpperAlpha = FMath::SmoothStep(0.0f, 1.0f, UpperBlend);
	TimeSinceAttack += DeltaSeconds;

	// Hit
	State.HitAlpha = 0.0f;
	if (bHitActive)
	{
		State.HitTime += DeltaSeconds;
		const float Length = Anims.Hit->GetPlayLength();
		bHitActive = State.HitTime < Length;
		State.HitTime = FMath::Min(State.HitTime, Length);
		State.HitAlpha = FMath::Clamp((Length - State.HitTime) / 0.12f, 0.0f, 1.0f);
		// Keep a readable flinch without throwing the gun off target during a burst.
		if (State.Upper == Anims.Attack)
		{
			State.HitAlpha *= FMath::Lerp(1.0f, AimingFlinchScale, State.UpperAlpha);
		}
	}

	GetProxyOnGameThread<FDERoleAnimInstanceProxy>().State = State;
}

// Copyright Epic Games, Inc. All Rights Reserved.

using UnrealBuildTool;

/** The downloadable demo: the game with the learned policy running inside it. See tools/demo/README.md. */
public class DEDemoTarget : DETarget
{
	public DEDemoTarget(TargetInfo Target) : base(Target)
	{
		ProjectDefinitions.Add("DE_PORTABLE_DEMO=1");
	}
}

// Copyright Epic Games, Inc. All Rights Reserved.

#include "DE.h"
#include "Modules/ModuleManager.h"

#include "GameMapsSettings.h"
#include "Private/Demo/DEDemoDirector.h"

class FDEModule : public FDefaultGameModuleImpl
{
	virtual void StartupModule() override
	{
		// The packaged demo holds only this map; the project's start map stays as it is.
		if (DEDemo::IsEnabled())
		{
			UGameMapsSettings::SetGameDefaultMap(DEDemo::Map);
		}
	}
};

IMPLEMENT_PRIMARY_GAME_MODULE( FDEModule, DE, "DE" );
 
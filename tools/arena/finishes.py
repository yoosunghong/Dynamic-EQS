"""Foundry palette in linear RGB. Metalness, roughness and emission in the last columns."""
SURFACES = {
    'Pavement': ((.225,.24,.24), .05, .67, 0),
    'Service': ((.096,.123,.14), .16, .56, 0),
    'Cement': ((.40,.395,.36), .02, .76, 0),
    'Gunmetal': ((.095,.125,.15), .66, .44, 0),
    'Inset': ((.025,.035,.042), .38, .64, 0),
    'Steel': ((.37,.41,.415), .78, .36, 0),
    'Enamel': ((.66,.63,.53), .22, .54, 0),
    'Ochre': ((.88,.36,.036), .28, .46, 0),
    'Signal': ((.57,.045,.013), .32, .46, 0),
    'Marine': ((.016,.19,.39), .32, .46, 0),
    'Copper': ((.32,.122,.055), .65, .46, 0),
    'Glass': ((.035,.105,.145), .48, .18, 0),
    'Lamp': ((.69,.88,1), .12, .29, 6),
    'Amber': ((1,.395,.035), .12, .29, 7),
    'Hot': ((1,.042,.012), .12, .29, 8),
    'Cold': ((.018,.49,1), .12, .29, 8),
}
# Radius and height are in metres. Seed and speed travel in UV1.
PARTICLES = {'Claim': ('Amber', 2.6), 'DeployRed': ('Hot', 3.8), 'DeployBlue': ('Cold', 3.8)}

"""NX batch journal for the CNC examples. Creates a block, a turning shaft and an X-axis rotary shaft."""

from pathlib import Path

import NXOpen
import NXOpen.Features as Features


def create_part(filename, cylindrical, horizontal=False):
    output = Path(__file__).parent / filename
    if output.exists():
        raise FileExistsError(str(output))
    part = NXOpen.Session.GetSession().Parts.NewDisplay(str(output), NXOpen.Part.Units.Millimeters)
    for blank, name in enumerate(("PART", "BLANK")):
        if cylindrical:
            builder = part.Features.CreateCylinderBuilder(Features.Feature.Null)
        else:
            builder = part.Features.CreateBlockFeatureBuilder(Features.Feature.Null)
        try:
            if cylindrical:
                builder.Type = Features.CylinderBuilder.Types.AxisDiameterAndHeight
                axis = (1.0, 0.0, 0.0) if horizontal else (0.0, 0.0, 1.0)
                builder.Origin = NXOpen.Point3d(*(-60.0 * v for v in axis))
                builder.Direction = NXOpen.Vector3d(*axis)
                builder.Diameter.RightHandSide = "40" if blank else "30"
                builder.Height.RightHandSide = "62" if blank else "60"
            else:
                builder.Type = Features.BlockFeatureBuilder.Types.OriginAndEdgeLengths
                origin = NXOpen.Point3d(-2.0, -2.0, -1.0) if blank else NXOpen.Point3d(0.0, 0.0, 0.0)
                lengths = ("34", "24", "13") if blank else ("30", "20", "10")
                builder.SetOriginAndLengths(origin, *lengths)
            body = builder.Commit().GetBodies()[0]
            body.SetName(name)
            if blank:
                body.Blank()
        finally:
            builder.Destroy()
    status = part.Save(NXOpen.BasePart.SaveComponents.FalseValue, NXOpen.BasePart.CloseAfterSave.FalseValue)
    try:
        if status.NumberUnsavedParts or status.NumberUnsavedObjects:
            raise RuntimeError("Could not save " + filename)
    finally:
        status.Dispose()


if __name__ == "__main__":
    create_part("mill.prt", False)
    create_part("shaft.prt", True)
    create_part("shaft_x.prt", True, horizontal=True)

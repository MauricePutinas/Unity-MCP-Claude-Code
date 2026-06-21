"""Test des Blender-Headless-Runners: Status + Modell erzeugen + GLB exportieren."""
import json
from unity_hub_mcp import server as s

print("STATUS:", json.dumps(s.blender_status(), ensure_ascii=False, default=str)[:600])

OUT = r"C:\Users\DeinName\__mcp_assets\bltest.glb"
SCRIPT = """
import bpy, os
# Szene leeren
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete()
# beveltes Wuerfel-Prop
bpy.ops.mesh.primitive_cube_add(size=2)
ob = bpy.context.active_object
m = ob.modifiers.new("Bevel", 'BEVEL'); m.width = 0.12; m.segments = 2
bpy.ops.object.modifier_apply(modifier="Bevel")
bpy.ops.object.shade_smooth()
# Material (Principled BSDF)
mat = bpy.data.materials.new("Crate"); mat.use_nodes = True
b = mat.node_tree.nodes.get("Principled BSDF")
b.inputs["Base Color"].default_value = (0.25, 0.55, 1.0, 1.0)
b.inputs["Metallic"].default_value = 0.6
b.inputs["Roughness"].default_value = 0.3
ob.data.materials.append(mat)
# Export GLB fuer Unity
out = mcp_args()[0]
os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=True)
mcp_result({"ok": True, "out": out, "exists": os.path.exists(out),
            "size": os.path.getsize(out) if os.path.exists(out) else 0,
            "verts": len(ob.data.vertices)})
"""

r = s.blender_run_python(script=SCRIPT, args=[OUT])
print("\nRUN:", json.dumps(r, ensure_ascii=False, default=str)[:1800])

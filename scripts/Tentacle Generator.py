import bpy
import re
from mathutils import Matrix


# Checks if the selected object to copy is one of the tentacle armatures.
def is_tentacle_rig(obj):
    return obj and obj.type == 'ARMATURE' and re.match(r"^tentacle_\d+_rig$", obj.name)


#  Finds the tentacle number from names like tentacle_01_rig or tentacle_03_mesh
def get_tentacle_index_from_name(name):
    match = re.search(r"tentacle_(\d+)_", name)
    return match.group(1) if match else None


# Gets the active selected tentacle rig
def get_active_tentacle_rig():
    active = bpy.context.view_layer.objects.active
    return active if is_tentacle_rig(active) else None


#finds the first unused tentacle number, this lets the tool fill gaps, like making tentacle_02 if it was deleted previously.
def get_first_available_tentacle_index():
    used = set()

    for obj in bpy.data.objects:
        match = re.match(r"^tentacle_(\d+)_rig$", obj.name)
        if match:
            used.add(int(match.group(1)))

    index = 1
    while index in used:
        index += 1

    return f"{index:02d}"


# Finds the mesh that belongs to the selected rig.
# First it checks the expected name, then falls back to checking Armature modifiers.
def find_matching_mesh_for_rig(rig):
    source_index = get_tentacle_index_from_name(rig.name)
    expected_name = f"tentacle_{source_index}_mesh"

    mesh = bpy.data.objects.get(expected_name)
    if mesh and mesh.type == 'MESH':
        return mesh

    for obj in bpy.data.objects:
        if obj.type != 'MESH':
            continue

        for mod in obj.modifiers:
            if mod.type == 'ARMATURE' and mod.object == rig:
                return obj

    return None


# Renames duplicated bones so they match the new tentacle number 
#(ex: tentacle_02 has bones like: tentacle_02_02, tentacle_02_03, etc).
def rename_bones(new_rig, old_index, new_index):
    bpy.context.view_layer.objects.active = new_rig
    new_rig.select_set(True)

    bpy.ops.object.mode_set(mode='EDIT')

    for bone in new_rig.data.edit_bones:
        bone.name = bone.name.replace(
            f"tentacle_{old_index}_",
            f"tentacle_{new_index}_"
        )

    bpy.ops.object.mode_set(mode='OBJECT')


# Removes copied Child Of constraints from the generated tentacle.
# Let's them get manually set to the user's preference, rather than constraining the generated tentacles..
def remove_child_of_constraints(new_rig):
    for pb in new_rig.pose.bones:
        for constraint in list(pb.constraints):
            if constraint.type == 'CHILD_OF':
                pb.constraints.remove(constraint)


# Mirrors the generated rig across the global X axis using matrix mirroring for moving tentacle the exact opposite position.
def mirror_generated_tentacle(source_rig, new_rig):
    mirror_matrix = Matrix.Scale(-1, 4, (1, 0, 0))
    new_rig.matrix_world = mirror_matrix @ source_rig.matrix_world


# Makes sure the generated mesh is controlled by the generated rig, not the source rig.
def reconnect_mesh_to_rig(mesh, rig):
    has_armature_modifier = False

    for mod in mesh.modifiers:
        if mod.type == 'ARMATURE':
            mod.object = rig
            has_armature_modifier = True

    if not has_armature_modifier:
        mod = mesh.modifiers.new(name="Armature", type='ARMATURE')
        mod.object = rig

    # Parents mesh to  rig while keeping it visually in the same place.
    world_matrix = mesh.matrix_world.copy()
    mesh.parent = rig
    mesh.matrix_parent_inverse = rig.matrix_world.inverted()
    mesh.matrix_world = world_matrix


#Main function that duplicates the selected tentacle rig and mesh, renames everything,
# reconnects the mesh, mirrors the new rig, and selects the generated pair.
def duplicate_tentacle_from_selected():
    source_rig = get_active_tentacle_rig()

    if not source_rig:
        raise Exception("Please select a tentacle rig first.")

    source_mesh = find_matching_mesh_for_rig(source_rig)

    if not source_mesh:
        raise Exception("Could not find matching tentacle mesh for selected rig.")

    old_index = get_tentacle_index_from_name(source_rig.name)
    new_index = get_first_available_tentacle_index()

    # Duplicate rig object data
    new_rig = source_rig.copy()
    new_rig.data = source_rig.data.copy()
    new_rig.animation_data_clear()
    new_rig.name = f"tentacle_{new_index}_rig"
    new_rig.data.name = f"tentacle_{new_index}_armature"

    # Duplicate mesh data
    new_mesh = source_mesh.copy()
    new_mesh.data = source_mesh.data.copy()
    new_mesh.animation_data_clear()
    new_mesh.name = f"tentacle_{new_index}_mesh"
    new_mesh.data.name = f"tentacle_{new_index}_mesh_data"

    # Link the generated rig and mesh into the same collection as source.
    collection = source_rig.users_collection[0] if source_rig.users_collection else bpy.context.collection
    collection.objects.link(new_rig)
    collection.objects.link(new_mesh)

    # start the duplicate at the same transform as the source (which later gets mirrored).
    new_rig.matrix_world = source_rig.matrix_world.copy()
    new_mesh.matrix_world = source_mesh.matrix_world.copy()

    # clear copied object parenting from the generated rig
    new_rig.parent = None
    new_rig.matrix_parent_inverse.identity()

    # connect the new mesh to the new rig before mirroring.
    reconnect_mesh_to_rig(new_mesh, new_rig)

    # mirror the generated rig. The mesh follows due to rig connection.
    mirror_generated_tentacle(source_rig, new_rig)

    # rename bones from old tentacle number to new tentacle number.
    rename_bones(new_rig, old_index, new_index)

    # rename vertex groups so skin weights still match the renamed bones.
    for vg in new_mesh.vertex_groups:
        vg.name = vg.name.replace(
            f"tentacle_{old_index}_",
            f"tentacle_{new_index}_"
        )

    # Remove inherited Child Of constraints from the copied pose bones (caused to many issues with positioning upon generating)
    remove_child_of_constraints(new_rig)

    # Safety cleanup: keep the generated rig independent.
    new_rig.parent = None
    new_rig.matrix_parent_inverse.identity()

    # Safety reconnect after renaming and cleanup.
    reconnect_mesh_to_rig(new_mesh, new_rig)

    # Select the generated rig and mesh so the artist can work with them right away.
    bpy.ops.object.select_all(action='DESELECT')
    new_rig.select_set(True)
    new_mesh.select_set(True)
    bpy.context.view_layer.objects.active = new_rig

    return new_rig, new_mesh


class SUZANTHULU_OT_generate_tentacle(bpy.types.Operator):
    bl_idname = "suzanthulu.generate_tentacle"
    bl_label = "Generate Tentacle From Selected"

    def execute(self, context):
        try:
            new_rig, new_mesh = duplicate_tentacle_from_selected()
            self.report({'INFO'}, f"Generated {new_rig.name} and {new_mesh.name}")
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}


# UI panel 
class SUZANTHULU_PT_generator_panel(bpy.types.Panel):
    bl_label = "Suzanthulu Tentacle Generator"
    bl_idname = "SUZANTHULU_PT_generator_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Suzanthulu"

    def draw(self, context):
        layout = self.layout
        layout.operator("suzanthulu.generate_tentacle")


classes = [
    SUZANTHULU_OT_generate_tentacle,
    SUZANTHULU_PT_generator_panel,
]


def register():
    for cls in classes:
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            pass


def unregister():
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass


if __name__ == "__main__":
    register()
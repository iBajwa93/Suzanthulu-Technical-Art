import bpy
import math
import random
import re

# Check whether an object is one of our generated tentacle rigs.
def is_tentacle_rig(obj):
    return obj and obj.type == 'ARMATURE' and re.match(r"^tentacle_\d+_rig$", obj.name)

# Get the tentacle number from the rig name.
# Example: tentacle_03_rig is '03'
def get_tentacle_index(obj):
    match = re.search(r"tentacle_(\d+)_rig", obj.name)
    return match.group(1) if match else None

# Returns every currently selected tentacle rigs.
def get_selected_tentacle_rigs():
    return [obj for obj in bpy.context.selected_objects if is_tentacle_rig(obj)]

# Collect and sort the pose bones belonging to one tentacle
# sorting ensures the wave always travels from root to tip
def get_tentacle_pose_bones(rig):
    index = get_tentacle_index(rig)
    if not index:
        return []

    bones = []
    for pb in rig.pose.bones:
        if pb.name.startswith(f"tentacle_{index}_"):
            bones.append(pb)

    def bone_sort_key(pb):
        # keep the root first, then sort the numbered bones.
        if pb.name.endswith("_root"):
            return 1
        number = pb.name.split("_")[-1]
        return int(number) if number.isdigit() else 999

    bones.sort(key=bone_sort_key)
    return bones

def get_axis_settings():
    scene = bpy.context.scene

    use_x = scene.suzanthulu_use_x_axis
    use_y = scene.suzanthulu_use_y_axis
    use_z = scene.suzanthulu_use_z_axis

    if not use_x and not use_y and not use_z:
        use_x = True

    return use_x, use_y, use_z

# Give each tentacle its own procedural wavvy motion settings
#values are only created once and then reused 
def ensure_wave_state(rig):
    if "wave_phase" not in rig:
        rig["wave_phase"] = random.uniform(0, math.pi * 2)
    if "wave_speed" not in rig:
        rig["wave_speed"] = random.uniform(0.12, 0.22)
    if "wave_amplitude" not in rig:
        rig["wave_amplitude"] = random.uniform(0.08, 0.18)
    if "wave_spacing" not in rig:
        rig["wave_spacing"] = random.uniform(0.45, 0.75)

# generates a smooth wave-like pose for the current frame.
def apply_wave_pose(rig, frame):
    ensure_wave_state(rig)
    use_x, use_y, use_z = get_axis_settings()

    bones = get_tentacle_pose_bones(rig)

    for i, pb in enumerate(bones):
        pb.rotation_mode = 'XYZ'
        
        # increase movement gradually toward the tip
        falloff = i / max(len(bones) - 1, 1)

        # Calculate the wave angle using a sine function
        angle = math.sin(
            frame * rig["wave_speed"] +
            i * rig["wave_spacing"] +
            rig["wave_phase"]
        ) * rig["wave_amplitude"] * falloff
        
        # Clear the previous procedural rotation before beginning anew
        pb.rotation_euler = (0, 0, 0)

        if use_x:
            pb.rotation_euler.x = angle

        if use_y:
            pb.rotation_euler.y = angle * 0.75

        if use_z:
            pb.rotation_euler.z = angle * 0.35

##inserts keyframe upon clicking 
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)

# Similar to the subtle wave, but layers multiple waves
# together for a more energetic motion.
def apply_agitated_wave_pose(rig, frame):
    ensure_wave_state(rig)
    use_x, use_y, use_z = get_axis_settings()

    bones = get_tentacle_pose_bones(rig)

    for i, pb in enumerate(bones):
        pb.rotation_mode = 'XYZ'

        falloff = 0.70 + (i / max(len(bones) - 1, 1)) * 0.30

        # Main body movement.
        main_angle = math.sin(
            frame * (rig["wave_speed"] * 3.0) +
            i * (rig["wave_spacing"] * 1.7) +
            rig["wave_phase"]
        ) * (rig["wave_amplitude"] * 3.6) * falloff
        
        # Small high-frequency twitch.
        twitch_angle = math.sin(
            frame * (rig["wave_speed"] * 6.0) +
            i * 2.3 +
            rig["wave_phase"] * 0.5
        ) * (rig["wave_amplitude"] * 1.9) * falloff
        
        # Extra curl to break up the motion.
        curl_angle = math.cos(
            frame * (rig["wave_speed"] * 2.2) +
            i * (rig["wave_spacing"] * 1.2) +
            rig["wave_phase"]
        ) * (rig["wave_amplitude"] * 3.5) * falloff

        pb.rotation_euler = (0, 0, 0)

        if use_x:
            pb.rotation_euler.x = main_angle + twitch_angle

        if use_y:
            pb.rotation_euler.y = curl_angle 

        if use_z:
            pb.rotation_euler.z = main_angle * 0.55

##inserts keyframe upon clicking
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)

# Move forward on the timeline and update every selected tentacle.
def advance_motion(context, frame_step, motion_style="subtle"):
    rigs = get_selected_tentacle_rigs()

    context.scene.frame_current += frame_step
    frame = context.scene.frame_current

    for rig in rigs:
        if motion_style == "agitated":
            apply_agitated_wave_pose(rig, frame)
        else:
            apply_wave_pose(rig, frame)
            
# Reset every bone back to a neutral pose.
def reset_tentacle_pose(rig, frame):
    for pb in get_tentacle_pose_bones(rig):
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (0, 0, 0)
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)

# Remove animation keyframes from the selected tentacles.
def clear_tentacle_animation(rig):
    if rig.animation_data:
        rig.animation_data_clear()

    for pb in get_tentacle_pose_bones(rig):
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (0, 0, 0)
        
# Operators

class SUZANTHULU_OT_clear_tentacle_animation(bpy.types.Operator):
    bl_idname = "suzanthulu.clear_tentacle_animation"
    bl_label = "Clear Tentacle Animation Keyframes"

    def execute(self, context):
        rigs = get_selected_tentacle_rigs()

        for rig in rigs:
            clear_tentacle_animation(rig)

        self.report({'INFO'}, f"Cleared animation keyframes on {len(rigs)} tentacle rig(s).")
        return {'FINISHED'}

class SUZANTHULU_OT_randomize_pose(bpy.types.Operator):
    bl_idname = "suzanthulu.randomize_tentacle_pose"
    bl_label = "Randomize Tentacle Pose"

    def execute(self, context):
        rigs = get_selected_tentacle_rigs()
        frame = context.scene.frame_current

        for rig in rigs:
            rig["wave_phase"] = random.uniform(0, math.pi * 2)
            rig["wave_speed"] = random.uniform(0.12, 0.22)
            rig["wave_amplitude"] = random.uniform(0.08, 0.18)
            rig["wave_spacing"] = random.uniform(0.45, 0.75)

            apply_wave_pose(rig, frame)

        return {'FINISHED'}

class SUZANTHULU_OT_advance_subtle_4(bpy.types.Operator):
    bl_idname = "suzanthulu.advance_subtle_4"
    bl_label = "Subtle 4 Frames"

    def execute(self, context):
        advance_motion(context, 4, "subtle")
        return {'FINISHED'}

class SUZANTHULU_OT_advance_subtle_8(bpy.types.Operator):
    bl_idname = "suzanthulu.advance_subtle_8"
    bl_label = "Subtle 8 Frames"

    def execute(self, context):
        advance_motion(context, 8, "subtle")
        return {'FINISHED'}

class SUZANTHULU_OT_advance_subtle_16(bpy.types.Operator):
    bl_idname = "suzanthulu.advance_subtle_16"
    bl_label = "Subtle 16 Frames"

    def execute(self, context):
        advance_motion(context, 16, "subtle")
        return {'FINISHED'}

class SUZANTHULU_OT_advance_agitated_4(bpy.types.Operator):
    bl_idname = "suzanthulu.advance_agitated_4"
    bl_label = "Agitated 4 Frames"

    def execute(self, context):
        advance_motion(context, 4, "agitated")
        return {'FINISHED'}

class SUZANTHULU_OT_advance_agitated_8(bpy.types.Operator):
    bl_idname = "suzanthulu.advance_agitated_8"
    bl_label = "Agitated 8 Frames"

    def execute(self, context):
        advance_motion(context, 8, "agitated")
        return {'FINISHED'}

class SUZANTHULU_OT_advance_agitated_16(bpy.types.Operator):
    bl_idname = "suzanthulu.advance_agitated_16"
    bl_label = "Agitated 16 Frames"

    def execute(self, context):
        advance_motion(context, 16, "agitated")
        return {'FINISHED'}

class SUZANTHULU_OT_sync_selected(bpy.types.Operator):
    bl_idname = "suzanthulu.sync_selected_tentacles"
    bl_label = "Sync Selected Tentacles"

    def execute(self, context):
        rigs = get_selected_tentacle_rigs()
        active = context.view_layer.objects.active
        frame = context.scene.frame_current

        if not is_tentacle_rig(active):
            self.report({'WARNING'}, "Active object must be a tentacle rig.")
            return {'CANCELLED'}

        if active not in rigs:
            self.report({'WARNING'}, "Active tentacle rig must be selected.")
            return {'CANCELLED'}

        active_bones = get_tentacle_pose_bones(active)

        if not active_bones:
            self.report({'WARNING'}, "Active tentacle has no matching pose bones.")
            return {'CANCELLED'}

        ensure_wave_state(active)

        for rig in rigs:
            if rig == active:
                continue

            target_bones = get_tentacle_pose_bones(rig)

            if not target_bones:
                continue

            rig["wave_phase"] = active["wave_phase"]
            rig["wave_speed"] = active["wave_speed"]
            rig["wave_amplitude"] = active["wave_amplitude"]
            rig["wave_spacing"] = active["wave_spacing"]

            for active_pb, target_pb in zip(active_bones, target_bones):
                target_pb.rotation_mode = active_pb.rotation_mode
                target_pb.rotation_euler = active_pb.rotation_euler.copy()
                
#             #inserts keyframe upon clicking
                target_pb.keyframe_insert(data_path="rotation_euler", frame=frame)

        self.report({'INFO'}, "Selected tentacles synced exactly.")
        return {'FINISHED'}

class SUZANTHULU_OT_reset_motion(bpy.types.Operator):
    bl_idname = "suzanthulu.reset_tentacle_motion"
    bl_label = "Reset Tentacle Motion"

    def execute(self, context):
        rigs = get_selected_tentacle_rigs()
        frame = context.scene.frame_current

        for rig in rigs:
            reset_tentacle_pose(rig, frame)

        return {'FINISHED'}


# UI Panel


class SUZANTHULU_PT_motion_panel(bpy.types.Panel):
    bl_label = "Suzanthulu Procedural Motion"
    bl_idname = "SUZANTHULU_PT_motion_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Suzanthulu"

    def draw(self, context):
        layout = self.layout

        layout.label(text="Setup")
        layout.operator("suzanthulu.randomize_tentacle_pose")
        layout.operator("suzanthulu.sync_selected_tentacles")
        layout.operator("suzanthulu.reset_tentacle_motion")
        layout.operator("suzanthulu.clear_tentacle_animation")

        layout.separator()

        layout.label(text="Motion Axis")
        row = layout.row(align=True)
        row.prop(context.scene, "suzanthulu_use_x_axis", text="X")
        row.prop(context.scene, "suzanthulu_use_y_axis", text="Y")
        row.prop(context.scene, "suzanthulu_use_z_axis", text="Z")

        layout.separator()

        layout.label(text="Subtle")
        row = layout.row(align=True)
        row.operator("suzanthulu.advance_subtle_4", text="4")
        row.operator("suzanthulu.advance_subtle_8", text="8")
        row.operator("suzanthulu.advance_subtle_16", text="16")

        layout.separator()

        layout.label(text="Agitated")
        row = layout.row(align=True)
        row.operator("suzanthulu.advance_agitated_4", text="4")
        row.operator("suzanthulu.advance_agitated_8", text="8")
        row.operator("suzanthulu.advance_agitated_16", text="16")


# Register


classes = [
    SUZANTHULU_OT_clear_tentacle_animation,
    SUZANTHULU_OT_randomize_pose,
    SUZANTHULU_OT_advance_subtle_4,
    SUZANTHULU_OT_advance_subtle_8,
    SUZANTHULU_OT_advance_subtle_16,
    SUZANTHULU_OT_advance_agitated_4,
    SUZANTHULU_OT_advance_agitated_8,
    SUZANTHULU_OT_advance_agitated_16,
    SUZANTHULU_OT_sync_selected,
    SUZANTHULU_OT_reset_motion,
    SUZANTHULU_PT_motion_panel,
]

def register():
    bpy.types.Scene.suzanthulu_use_x_axis = bpy.props.BoolProperty(
        name="X Axis",
        default=True
    )

    bpy.types.Scene.suzanthulu_use_y_axis = bpy.props.BoolProperty(
        name="Y Axis",
        default=False
    )

    bpy.types.Scene.suzanthulu_use_z_axis = bpy.props.BoolProperty(
        name="Z Axis",
        default=True
    )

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

    if hasattr(bpy.types.Scene, "suzanthulu_use_x_axis"):
        del bpy.types.Scene.suzanthulu_use_x_axis

    if hasattr(bpy.types.Scene, "suzanthulu_use_y_axis"):
        del bpy.types.Scene.suzanthulu_use_y_axis

    if hasattr(bpy.types.Scene, "suzanthulu_use_z_axis"):
        del bpy.types.Scene.suzanthulu_use_z_axis

if __name__ == "__main__":
    register()
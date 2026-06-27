import bpy
import re


REPORT_TEXT_NAME = "Clipping Report"

DEFAULT_CLIPPING_THRESHOLD = 0.04
DEFAULT_FRAME_STEP = 1
REPORT_COOLDOWN_FRAMES = 8


# Checks if the object is one of the tentacle rigs.
def is_tentacle_rig(obj):
    return (
        obj
        and obj.type == 'ARMATURE'
        and re.match(r"^tentacle_\d+_rig$", obj.name)
    )


# gets the active selected tentacle rig
def get_active_rig():
    obj = bpy.context.view_layer.objects.active

    if not is_tentacle_rig(obj):
        return None

    return obj


# Pulls the number from the end of a bone name, ex: tentacle_01_04 becomes 4
def get_bone_number(pb):
    match = re.search(r"_(\d+)$", pb.name)
    return int(match.group(1)) if match else None


# Ignore root bones (they will sit within the head mesh anyway)
def should_ignore_bone(pb):
    if pb.name.endswith("_root"):
        return True

    return False


# Returns the bones that should be checked for clipping
def get_scan_bones(rig):
    return [pb for pb in rig.pose.bones if not should_ignore_bone(pb)]


# Direct parent/child bones supposed to be connected, so this clipping report is skipped.
def are_directly_connected(pb_a, pb_b):
    return pb_a.parent == pb_b or pb_b.parent == pb_a


# Decides whether two bones from the same rig or the same bone, should be skipped (prevents muiltiple false positives)
def should_skip_self_pair(pb_a, pb_b):
    if pb_a == pb_b:
        return True

    if are_directly_connected(pb_a, pb_b):
        return True

    return False


# Gets every other tentacle rig in the scene. This lets active rig check against surrounding tentacles.
def get_other_tentacle_rigs(active_rig):
    return [
        obj for obj in bpy.data.objects
        if obj != active_rig and is_tentacle_rig(obj)
    ]



# Distance Helpers


# Keeps a number inside a minimum and maximum range.
def clamp(value, min_value, max_value):
    return max(min_value, min(value, max_value))


# Measures the shortest distance between two bone segments

def segment_to_segment_distance(p1, q1, p2, q2):
    d1 = q1 - p1
    d2 = q2 - p2
    r = p1 - p2

    a = d1.dot(d1)
    e = d2.dot(d2)
    f = d2.dot(r)

    # If both segments are basically points, compare the points directly.
    if a <= 0.000001 and e <= 0.000001:
        return (p1 - p2).length

    # If the 1st segment is basically a point, compare it to the 2nd segment.
    if a <= 0.000001:
        s = 0.0
        t = clamp(f / e, 0.0, 1.0)
    else:
        c = d1.dot(r)

        # If the 2nd segment is basically a point, compare it to the 1st segment.
        if e <= 0.000001:
            t = 0.0
            s = clamp(-c / a, 0.0, 1.0)
        else:
            b = d1.dot(d2)
            denom = a * e - b * b

            if denom != 0.0:
                s = clamp((b * f - c * e) / denom, 0.0, 1.0)
            else:
                s = 0.0

            t = (b * s + f) / e

            if t < 0.0:
                t = 0.0
                s = clamp(-c / a, 0.0, 1.0)
            elif t > 1.0:
                t = 1.0
                s = clamp((b - c) / a, 0.0, 1.0)

    closest_1 = p1 + d1 * s
    closest_2 = p2 + d2 * t

    return (closest_1 - closest_2).length


# Converts pose bone head/tail positions into world spacethen checks the distance between those two bones.
def bone_distance_between_rigs(rig_a, pb_a, rig_b, pb_b):
    a_head = rig_a.matrix_world @ pb_a.head
    a_tail = rig_a.matrix_world @ pb_a.tail

    b_head = rig_b.matrix_world @ pb_b.head
    b_tail = rig_b.matrix_world @ pb_b.tail

    return segment_to_segment_distance(a_head, a_tail, b_head, b_tail)



# Report Helpers



# Stops the report from listing the same bone pair every single frame (Prevents overflow of redundant info).
def can_report_pair(pair_key, frame, last_reported):
    last_frame = last_reported.get(pair_key)

    if last_frame is None:
        last_reported[pair_key] = frame
        return True

    if frame - last_frame >= REPORT_COOLDOWN_FRAMES:
        last_reported[pair_key] = frame
        return True

    return False


# reuses the same Blender text block for every report.
def get_or_create_report_text():
    text = bpy.data.texts.get(REPORT_TEXT_NAME)

    if text is None:
        text = bpy.data.texts.new(REPORT_TEXT_NAME)

    return text


# Gets the current report contents for a popup window.
def get_report_text_body():
    text = bpy.data.texts.get(REPORT_TEXT_NAME)

    if not text:
        return "No Clipping Report found."

    return text.as_string()


# Writes the scan results into the Clipping Report text block.
def write_report(report_lines):
    text = get_or_create_report_text()
    text.clear()

    for line in report_lines:
        text.write(line + "\n")


# Clears the report without deleting the tool.
def clear_report():
    text = bpy.data.texts.get(REPORT_TEXT_NAME)

    if text:
        text.clear()


## Older method for opening the report in the Text Editor.
## (Kept here for now, but the popup operator is cleaner for the current workflow.)
#def open_report_text(context):
#    text = get_or_create_report_text()

#    for area in context.window.screen.areas:
#        if area.type == 'TEXT_EDITOR':
#            area.spaces.active.text = text
#            return True

#    context.area.type = 'TEXT_EDITOR'
#    context.area.spaces.active.text = text
#    return True



# Scanner


# Main scan function:
# Checks the active rig against itself and against the other tentacle rigs
def scan_active_rig():
    rig = get_active_rig()

    if not rig:
        raise Exception("Please select one tentacle rig first.")

    scene = bpy.context.scene

    start_frame = scene.suzanthulu_clip_start_frame
    end_frame = scene.suzanthulu_clip_end_frame
    frame_step = scene.suzanthulu_clip_frame_step
    threshold = scene.suzanthulu_clip_threshold

    if end_frame < start_frame:
        raise Exception("End frame must be greater than or equal to start frame.")

    # Save the current frame so the scan does not move the aniamtion keyframe somewhere else after scanning.
    original_frame = scene.frame_current

    issues_found = 0
    self_issues = 0
    other_issues = 0

    last_reported = {}

    report_lines = [
        "=================================",
        "CLIPPING REPORT",
        "=================================",
        "",
        f"Active Rig: {rig.name}",
        f"Frames Scanned: {start_frame} - {end_frame}",
        f"Frame Sampling: {frame_step}",
        f"Clipping Threshold: {threshold}",
        f"Report Cooldown: {REPORT_COOLDOWN_FRAMES} frames per bone pair",
        "",
    ]

    try:
        for frame in range(start_frame, end_frame + 1, frame_step):
            scene.frame_set(frame)

            active_bones = get_scan_bones(rig)

            # check for self conflicts inside the active rig.
            for i in range(len(active_bones)):
                for j in range(i + 1, len(active_bones)):
                    pb_a = active_bones[i]
                    pb_b = active_bones[j]

                    if should_skip_self_pair(pb_a, pb_b):
                        continue

                    distance = bone_distance_between_rigs(rig, pb_a, rig, pb_b)

                    if distance < threshold:
                        pair_key = tuple(sorted([
                            f"{rig.name}:{pb_a.name}",
                            f"{rig.name}:{pb_b.name}",
                        ]))

                        if not can_report_pair(pair_key, frame, last_reported):
                            continue

                        issues_found += 1
                        self_issues += 1

                        report_lines.append("---------------------------------")
                        report_lines.append("SELF RIG CONFLICT")
                        report_lines.append("---------------------------------")
                        report_lines.append(f"Frame {frame}")
                        report_lines.append(f"{pb_a.name} clipping with {pb_b.name}")
                        report_lines.append(f"Distance: {distance:.4f}")
                        report_lines.append("")

            # check the active rig against the other tentacle rigs in the scene.
            for other_rig in get_other_tentacle_rigs(rig):
                other_bones = get_scan_bones(other_rig)

                for pb_a in active_bones:
                    for pb_b in other_bones:
                        distance = bone_distance_between_rigs(
                            rig,
                            pb_a,
                            other_rig,
                            pb_b
                        )

                        if distance < threshold:
                            pair_key = tuple(sorted([
                                f"{rig.name}:{pb_a.name}",
                                f"{other_rig.name}:{pb_b.name}",
                            ]))

                            if not can_report_pair(pair_key, frame, last_reported):
                                continue

                            issues_found += 1
                            other_issues += 1

                            report_lines.append("---------------------------------")
                            report_lines.append("OTHER RIG CONFLICT")
                            report_lines.append("---------------------------------")
                            report_lines.append(f"Frame {frame}")
                            report_lines.append(
                                f"{pb_a.name} clipping with {other_rig.name}: {pb_b.name}"
                            )
                            report_lines.append(f"Distance: {distance:.4f}")
                            report_lines.append("")

    finally:
        # Always restore the original saved frame, even if the scan errors.
        scene.frame_set(original_frame)

    summary_lines = [
        "",
        "=================================",
        "SUMMARY",
        "=================================",
        f"Total Clipping Issues Found: {issues_found}",
        f"Self Rig Conflicts: {self_issues}",
        f"Other Rig Conflicts: {other_issues}",
        "",
    ]

    report_lines[9:9] = summary_lines

    if issues_found == 0:
        report_lines.append("---------------------------------")
        report_lines.append("No clipping detected.")
        report_lines.append("---------------------------------")

    write_report(report_lines)

    return issues_found



# Operators



class SUZANTHULU_OT_scan_clipping(bpy.types.Operator):
    bl_idname = "suzanthulu.scan_clipping"
    bl_label = "Scan Active Rig"

    def execute(self, context):
        try:
            count = scan_active_rig()

            self.report(
                {'INFO'},
                f"Scan complete. {count} clipping issues found."
            )

            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}


class SUZANTHULU_OT_clear_clipping_report(bpy.types.Operator):
    bl_idname = "suzanthulu.clear_clipping_report"
    bl_label = "Clear Report"

    def execute(self, context):
        clear_report()
        self.report({'INFO'}, "Clipping Report cleared.")
        return {'FINISHED'}


# Popup viewer upon button click so the animator does not have to switch to the Text Editor.
class SUZANTHULU_OT_open_clipping_report(bpy.types.Operator):
    bl_idname = "suzanthulu.open_clipping_report"
    bl_label = "Open Clipping Report"

    def execute(self, context):
        return {'FINISHED'}

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=700)

    def draw(self, context):
        layout = self.layout
        report_text = get_report_text_body()

        lines = report_text.split("\n")

        for line in lines[:80]:
            layout.label(text=line)

        if len(lines) > 80:
            layout.separator()
            layout.label(text=f"... {len(lines) - 80} more lines hidden.")
            layout.label(text='Open the "Clipping Report" text file for the full report.')



# UI Panel

class SUZANTHULU_PT_clipping_detector_panel(bpy.types.Panel):
    bl_label = "Suzanthulu Self-Clipping Detector"
    bl_idname = "SUZANTHULU_PT_clipping_detector_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Suzanthulu"

    def draw(self, context):
        layout = self.layout
        scene = context.scene


        layout.separator()

        layout.label(text="Scan Range")
        row = layout.row(align=True)
        row.prop(scene, "suzanthulu_clip_start_frame", text="Start")
        row.prop(scene, "suzanthulu_clip_end_frame", text="End")

        layout.prop(scene, "suzanthulu_clip_frame_step", text="Frame Sampling")
        layout.prop(scene, "suzanthulu_clip_threshold", text="Threshold")

        layout.separator()

        layout.operator("suzanthulu.scan_clipping")
        layout.operator("suzanthulu.open_clipping_report")
        layout.operator("suzanthulu.clear_clipping_report")



# Register



classes = [
    SUZANTHULU_OT_scan_clipping,
    SUZANTHULU_OT_clear_clipping_report,
    SUZANTHULU_OT_open_clipping_report,
    SUZANTHULU_PT_clipping_detector_panel,
]


def register():
    bpy.types.Scene.suzanthulu_clip_start_frame = bpy.props.IntProperty(
        name="Start Frame",
        default=1,
        min=1
    )

    bpy.types.Scene.suzanthulu_clip_end_frame = bpy.props.IntProperty(
        name="End Frame",
        default=1000,
        min=1
    )

    bpy.types.Scene.suzanthulu_clip_frame_step = bpy.props.IntProperty(
        name="Frame Sampling",
        default=DEFAULT_FRAME_STEP,
        min=1
    )

    bpy.types.Scene.suzanthulu_clip_threshold = bpy.props.FloatProperty(
        name="Clipping Threshold",
        default=DEFAULT_CLIPPING_THRESHOLD,
        min=0.001,
        precision=3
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

    for prop_name in [
        "suzanthulu_clip_start_frame",
        "suzanthulu_clip_end_frame",
        "suzanthulu_clip_frame_step",
        "suzanthulu_clip_threshold",
    ]:
        if hasattr(bpy.types.Scene, prop_name):
            delattr(bpy.types.Scene, prop_name)


if __name__ == "__main__":
    register()
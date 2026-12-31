extends Node2D
## Autonomous Studio Pro — Lane C Godot 4.8 2D World, MultiMesh, Shockwave & Physics Director (v31.0)
## Reads `--shot-json <path>`, builds GPU-batched MultiMeshInstance2D swarms, 2D RigidBody2D
## physics avalanches/orbital gravity, shockwave rings, Sprite2D backdrop/actors, and 2D HDR Bloom.

var _total_frames: int = 90
var _fps: float = 30.0
var _frame_idx: int = 0
var _camera: Camera2D
var _cam_keyframes: Array = []

var _multimesh_inst: MultiMeshInstance2D
var _swarm_pos: PackedVector2Array = PackedVector2Array()
var _swarm_vel: PackedVector2Array = PackedVector2Array()
var _swarm_radii: PackedFloat32Array = PackedFloat32Array()
var _world_size: Vector2 = Vector2(1920.0, 1080.0)

var _shockwave_color: Color = Color.html("#38D9F5")
var _shockwave_at_sec: float = -1.0


func _ready() -> void:
	var shot_json_path: String = _get_arg_value("--shot-json")
	if shot_json_path == "" or not FileAccess.file_exists(shot_json_path):
		push_error("MainDirector: missing --shot-json")
		get_tree().quit(2)
		return

	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(shot_json_path))
	if typeof(parsed) != TYPE_DICTIONARY:
		push_error("MainDirector: invalid shot JSON")
		get_tree().quit(2)
		return

	var spec: Dictionary = parsed
	_total_frames = maxi(1, int(spec.get("totalFrames", 90)))
	_fps = maxf(1.0, float(spec.get("fps", 30.0)))
	var w: float = float(spec.get("width", 1920))
	var h: float = float(spec.get("height", 1080))
	_world_size = Vector2(w, h)
	var payload: Dictionary = spec.get("payload", {})
	var media_paths: Dictionary = spec.get("mediaPaths", {})

	# 1. Backdrop (loaded image texture OR deep Kurzgesagt cosmic gradient rect)
	var bg_key: String = str(payload.get("backdropImageKey", ""))
	if bg_key != "" and media_paths.has(bg_key) and FileAccess.file_exists(str(media_paths[bg_key])):
		var img: Image = Image.load_from_file(str(media_paths[bg_key]))
		if img != null and not img.is_empty():
			var tex: ImageTexture = ImageTexture.create_from_image(img)
			var spr: Sprite2D = Sprite2D.new()
			spr.texture = tex
			spr.position = Vector2(w * 0.5, h * 0.5)
			var sc: float = maxf(w / maxf(1.0, float(img.get_width())), h / maxf(1.0, float(img.get_height())))
			spr.scale = Vector2(sc, sc)
			add_child(spr)
	else:
		var bg: ColorRect = ColorRect.new()
		bg.color = Color.html(str(payload.get("skyTopColor", "#0B1026")))
		bg.size = Vector2(w * 2.0, h * 2.0)
		bg.position = Vector2(-w * 0.5, -h * 0.5)
		add_child(bg)

	if bool(payload.get("bloom", true)):
		var we: WorldEnvironment = WorldEnvironment.new()
		var env: Environment = Environment.new()
		env.background_mode = Environment.BG_CANVAS
		env.glow_enabled = true
		env.glow_intensity = float(payload.get("bloomIntensity", 0.6))
		env.glow_bloom = 0.28
		we.environment = env
		add_child(we)

	# 2. Camera2D
	_camera = Camera2D.new()
	_camera.position = Vector2(w * 0.5, h * 0.5)
	_camera.enabled = true
	add_child(_camera)
	_cam_keyframes = payload.get("cameraKeyframes", [])

	# 3. GPU-batched MultiMeshInstance2D Swarm (1 draw call for hundreds of entities!)
	var swarm_count: int = int(payload.get("swarmCount", 64))
	if swarm_count > 0:
		_setup_multimesh_swarm(swarm_count, w, h, payload)

	# 4. Particle emitter preset
	var particle_preset: String = str(payload.get("particlePreset", "stardust"))
	_spawn_particles(particle_preset, w, h, payload)
	if particle_preset == "explosion_burst" or particle_preset == "shockwave_ring" or payload.has("shockwaveAtSec"):
		_shockwave_at_sec = float(payload.get("shockwaveAtSec", 0.15))
		_shockwave_color = Color.html(str(payload.get("accentColor", "#38D9F5")))

	# 5. Optional 2D RigidBody2D Physics Preset (`coin_avalanche` | `debris_blast`)
	var phys_preset: String = str(payload.get("physicsPreset", ""))
	if phys_preset != "":
		_spawn_physics_world(phys_preset, w, h, payload)


func _setup_multimesh_swarm(count: int, w: float, h: float, payload: Dictionary) -> void:
	var qmesh: QuadMesh = QuadMesh.new()
	qmesh.size = Vector2(1.0, 1.0)
	var mm: MultiMesh = MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_2D
	mm.use_colors = true
	mm.mesh = qmesh
	mm.instance_count = count

	var col_a: Color = Color.html(str(payload.get("accentColor", "#38D9F5")))
	var col_b: Color = Color.html("#FFB830")
	var col_c: Color = Color.html("#FF4D6D")

	_swarm_pos.resize(count)
	_swarm_vel.resize(count)
	_swarm_radii.resize(count)
	for i in range(count):
		var px: float = fmod(float(i * 197 + 53), w)
		var py: float = fmod(float(i * 313 + 97), h * 0.82) + h * 0.09
		var r: float = 12.0 + float((i * 13) % 22)
		_swarm_pos[i] = Vector2(px, py)
		_swarm_vel[i] = Vector2(52.0 + float((i * 29) % 110), sin(float(i)) * 26.0)
		_swarm_radii[i] = r
		mm.set_instance_transform_2d(i, Transform2D(0.0, Vector2(r, r), 0.0, Vector2(px, py)))
		mm.set_instance_color(i, col_a if (i % 3 == 0) else (col_c if (i % 5 == 0) else col_b))

	_multimesh_inst = MultiMeshInstance2D.new()
	_multimesh_inst.multimesh = mm
	add_child(_multimesh_inst)


func _spawn_physics_world(preset: String, w: float, h: float, payload: Dictionary) -> void:
	# Ground floor collider
	var floor_body: StaticBody2D = StaticBody2D.new()
	floor_body.position = Vector2(w * 0.5, h - 36.0)
	var floor_col: CollisionShape2D = CollisionShape2D.new()
	var rect_shape: RectangleShape2D = RectangleShape2D.new()
	rect_shape.size = Vector2(w * 1.4, 72.0)
	floor_col.shape = rect_shape
	floor_body.add_child(floor_col)
	add_child(floor_body)

	var body_count: int = mini(120, maxi(12, int(payload.get("physicsCount", 42))))
	var gold: Color = Color.html(str(payload.get("physicsColor", "#FFB830")))
	for i in range(body_count):
		var rb: RigidBody2D = RigidBody2D.new()
		rb.mass = 1.0
		rb.gravity_scale = 1.35
		if preset == "debris_blast":
			rb.position = Vector2(w * 0.5 + float((i % 7) - 3) * 18.0, h * 0.55 - float(i / 7) * 16.0)
			var ang: float = (TAU * float(i)) / float(body_count)
			rb.linear_velocity = Vector2(cos(ang) * (220.0 + float((i * 37) % 280)), -absf(sin(ang)) * 420.0)
		else:
			rb.position = Vector2(w * 0.25 + fmod(float(i * 67), w * 0.5), -30.0 - float(i) * 22.0)

		var cshape: CollisionShape2D = CollisionShape2D.new()
		var circ: CircleShape2D = CircleShape2D.new()
		var rad: float = 13.0 + float(i % 4) * 4.0
		circ.radius = rad
		cshape.shape = circ
		rb.add_child(cshape)

		var vis: Polygon2D = Polygon2D.new()
		var pts: PackedVector2Array = PackedVector2Array()
		for k in range(10):
			var a: float = (TAU * float(k)) / 10.0
			pts.append(Vector2(cos(a) * rad, sin(a) * rad))
		vis.polygon = pts
		vis.color = gold if (i % 2 == 0) else Color.html("#38D9F5")
		rb.add_child(vis)
		add_child(rb)


func _process(delta: float) -> void:
	if _frame_idx >= _total_frames:
		get_tree().quit(0)
		return
	var sec: float = float(_frame_idx) / _fps
	if _multimesh_inst != null:
		var mm: MultiMesh = _multimesh_inst.multimesh
		for i in range(_swarm_pos.size()):
			var p: Vector2 = _swarm_pos[i] + _swarm_vel[i] * delta
			p.y += sin(sec * 2.6 + float(i)) * 0.7
			if p.x > _world_size.x + 40.0:
				p.x = -40.0
			_swarm_pos[i] = p
			var r: float = _swarm_radii[i] * (0.92 + 0.12 * sin(sec * 3.2 + float(i)))
			mm.set_instance_transform_2d(i, Transform2D(sec * 0.8, Vector2(r, r), 0.0, p))
	_update_camera(sec)
	if _shockwave_at_sec >= 0.0:
		queue_redraw()
	_frame_idx += 1


func _draw() -> void:
	if _shockwave_at_sec < 0.0:
		return
	var sec: float = float(_frame_idx) / _fps
	var bt: float = sec - _shockwave_at_sec
	if bt > 0.0 and bt < 1.35:
		var p: float = bt / 1.35
		var rad: float = (1.0 - pow(1.0 - p, 3.0)) * _world_size.x * 0.45
		var c: Color = _shockwave_color
		c.a = (1.0 - p) * 0.82
		draw_arc(_world_size * 0.5, rad, 0.0, TAU, 64, c, maxf(2.0, 16.0 * (1.0 - p)))


func _update_camera(sec: float) -> void:
	if _cam_keyframes.is_empty():
		return
	var cur: Dictionary = _cam_keyframes[0]
	for kf in _cam_keyframes:
		if sec >= float(kf.get("atSec", 0.0)):
			cur = kf
	var z: float = maxf(0.25, float(cur.get("zoom", 1.0)))
	_camera.zoom = Vector2(z, z)


func _spawn_particles(preset: String, w: float, h: float, payload: Dictionary) -> void:
	var p: CPUParticles2D = CPUParticles2D.new()
	p.position = Vector2(w * 0.5, h * 0.5)
	p.amount = int(payload.get("particleCount", 120))
	p.lifetime = 3.0
	p.preprocess = 1.5
	p.emission_shape = CPUParticles2D.EMISSION_SHAPE_RECTANGLE
	p.emission_rect_extents = Vector2(w * 0.55, h * 0.55)
	p.gravity = Vector2(0, 140) if preset == "rain_storm" else Vector2(-18, -6)
	p.initial_velocity_min = 60.0 if preset == "explosion_burst" else 8.0
	p.initial_velocity_max = 310.0 if preset == "explosion_burst" else 28.0
	p.scale_amount_min = 2.0
	p.scale_amount_max = 6.5
	p.color = Color.html(str(payload.get("particleColor", "#38D9F5")))
	add_child(p)


func _get_arg_value(flag: String) -> String:
	var args: PackedStringArray = OS.get_cmdline_user_args()
	for i in range(args.size() - 1):
		if args[i] == flag:
			return args[i + 1]
	return ""

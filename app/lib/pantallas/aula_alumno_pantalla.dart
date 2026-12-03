import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../config.dart';
import '../repositorios/aula_alumno_repositorio.dart';
import '../servicios/sesion.dart';
import '../widgets/estado.dart';

const _azul = Color(0xFF4F46E5);
const _oscuro = Color(0xFF0F172A);
const _gris = Color(0xFF64748B);
const _verde = Color(0xFF059669);
const _naranja = Color(0xFFB45309);
const _rojo = Color(0xFFDC2626);
const _cian = Color(0xFF0891B2);
const _dias = [
  'Lunes',
  'Martes',
  'Miércoles',
  'Jueves',
  'Viernes',
  'Sábado',
  'Domingo',
];

String _texto(dynamic valor, [String respaldo = '—']) {
  final s = valor?.toString().trim() ?? '';
  return s.isEmpty ? respaldo : s;
}

List<Map<String, dynamic>> _lista(dynamic valor) => valor is List
    ? valor.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList()
    : [];

String _nombre(Map<String, dynamic> p) =>
    '${_texto(p['nombre'], '')} ${_texto(p['apellidos'], '')}'.trim();
String _iniciales(Map<String, dynamic> p) {
  final partes = _nombre(p)
      .split(RegExp(r'\s+'))
      .where((s) => s.isNotEmpty)
      .toList();
  return partes.isEmpty
      ? '?'
      : partes
            .take(2)
            .map((s) => String.fromCharCode(s.runes.first).toUpperCase())
            .join();
}

String _hora(dynamic valor) {
  final s = _texto(valor);
  return RegExp(r'^\d{2}:\d{2}').hasMatch(s) ? s.substring(0, 5) : s;
}

String _fecha(dynamic valor) {
  final f = DateTime.tryParse(_texto(valor));
  if (f == null) return _texto(valor, 'Sin fecha');
  // Una fecha de asistencia es un día escolar, no un instante UTC.
  final d = f;
  String dos(int n) => n.toString().padLeft(2, '0');
  final fecha = '${dos(d.day)}/${dos(d.month)}/${d.year}';
  return fecha;
}

String _dia(dynamic valor) {
  final n = int.tryParse('$valor');
  return n != null && n >= 1 && n <= 7 ? _dias[n - 1] : 'Día no indicado';
}

class AulaAlumnoPantalla extends StatefulWidget {
  const AulaAlumnoPantalla({super.key});
  @override
  State<AulaAlumnoPantalla> createState() => _AulaAlumnoState();
}

class _AulaAlumnoState extends State<AulaAlumnoPantalla> {
  late final AulaAlumnoRepositorio repo;
  int? profesorId;
  late Future<Map<String, dynamic>> perfil;

  @override
  void initState() {
    super.initState();
    repo = AulaAlumnoRepositorio(context.read<Sesion>().api, simulacion: demo);
  }

  void abrirPerfil(int id) => setState(() {
    profesorId = id;
    perfil = repo.profesor(id);
  });

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Column(
        children: [
          Container(
            color: Colors.white,
            child: const TabBar(
              labelColor: _azul,
              tabs: [
                Tab(icon: Icon(Icons.menu_book_rounded), text: 'Materias'),
                Tab(
                  icon: Icon(Icons.calendar_today_outlined),
                  text: 'Asistencias',
                ),
              ],
            ),
          ),
          Expanded(
            child: TabBarView(
              children: [
                profesorId == null
                    ? _Consulta(
                        cargar: repo.materias,
                        titulo: 'Mis materias',
                        subtitulo: 'Consulta tus profesores y horarios.',
                        vacio: 'No tienes materias inscritas.',
                        contenido: (items) => items.map(_materia).toList(),
                      )
                    : _perfil(),
                _Consulta(
                  cargar: repo.asistencias,
                  titulo: 'Mis asistencias',
                  subtitulo: 'Consulta tu historial y porcentaje por materia.',
                  vacio: 'Todavía no tienes asistencias registradas.',
                  contenido: _asistencias,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _materia(Map<String, dynamic> m) {
    final raw = m['profesor'];
    final p = raw is Map ? Map<String, dynamic>.from(raw) : <String, dynamic>{};
    final id = int.tryParse('${p['profesor_id']}');
    final horarios = _lista(m['horario']);
    horarios.sort((a, b) {
      final dia = (int.tryParse('${a['dia_semana']}') ?? 8).compareTo(
        int.tryParse('${b['dia_semana']}') ?? 8,
      );
      return dia == 0
          ? _hora(a['hora_inicio']).compareTo(_hora(b['hora_inicio']))
          : dia;
    });
    return _tarjeta([
      _titulo(_texto(m['materia'], 'Materia')),
      Text(
        '${_texto(m['materia_clave'])} · Grupo ${_texto(m['grupo'])} · ${_texto(m['periodo'])}',
        style: const TextStyle(color: _gris),
      ),
      const Divider(height: 24),
      ListTile(
        contentPadding: EdgeInsets.zero,
        leading: _avatar(p),
        title: Text(_texto(_nombre(p), 'Profesor no indicado')),
        subtitle: Text(_texto(p['correo'], 'Correo no disponible')),
        trailing: const Icon(Icons.chevron_right_rounded),
        onTap: id == null ? null : () => abrirPerfil(id),
      ),
      const SizedBox(height: 8),
      const Text('Horario', style: TextStyle(fontWeight: FontWeight.bold)),
      if (horarios.isEmpty)
        const Text('Sin horario registrado', style: TextStyle(color: _gris)),
      for (final h in horarios)
        Padding(
          padding: const EdgeInsets.only(top: 8),
          child: Row(
            children: [
              const Icon(Icons.schedule_rounded, size: 18, color: _azul),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  '${_dia(h['dia_semana'])} · ${_hora(h['hora_inicio'])}–${_hora(h['hora_fin'])} · ${_texto(h['aula'], 'Aula por asignar')}',
                ),
              ),
            ],
          ),
        ),
    ]);
  }

  Widget _perfil() => FutureBuilder<Map<String, dynamic>>(
    future: perfil,
    builder: (context, snapshot) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: () => setState(() => profesorId = null),
              icon: const Icon(Icons.arrow_back),
              label: const Text('Volver a mis materias'),
            ),
          ),
          if (snapshot.connectionState == ConnectionState.waiting)
            const Center(child: CircularProgressIndicator(color: _azul))
          else if (snapshot.hasError)
            MensajeError(
              texto: '${snapshot.error}',
              reintentar: () => abrirPerfil(profesorId!),
            )
          else if (snapshot.hasData) ...[
            _tarjeta([
              Center(child: _avatar(snapshot.data!, grande: true)),
              const SizedBox(height: 12),
              Center(
                child: _titulo(_texto(_nombre(snapshot.data!), 'Profesor')),
              ),
              const SizedBox(height: 12),
              ListTile(
                leading: const Icon(Icons.email_outlined, color: _azul),
                title: const Text('Correo'),
                subtitle: Text(_texto(snapshot.data!['correo'])),
              ),
              ListTile(
                leading: const Icon(Icons.school_rounded, color: _azul),
                title: const Text('Centro académico'),
                subtitle: Text(_texto(snapshot.data!['centro'])),
              ),
            ]),
            const SizedBox(height: 16),
            _tarjeta([
              _titulo('Materias en común'),
              if (_lista(snapshot.data!['materias_en_comun']).isEmpty)
                const Text('Sin materias en común.'),
              for (final m in _lista(snapshot.data!['materias_en_comun']))
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.menu_book_rounded, color: _azul),
                  title: Text(_texto(m['materia'])),
                  subtitle: Text('Grupo ${_texto(m['grupo'])}'),
                ),
            ]),
          ],
        ],
      );
    },
  );

  List<Widget> _asistencias(List<Map<String, dynamic>> items) {
    final grupos = <String, List<Map<String, dynamic>>>{};
    for (final a in items) {
      (grupos[_texto(a['materia'], 'Materia')] ??= []).add(a);
    }
    return grupos.entries.map((g) {
      final registros = g.value
        ..sort((a, b) => _texto(b['fecha']).compareTo(_texto(a['fecha'])));
      final porcentajes = registros
          .map((e) => e['porcentaje_materia'])
          .whereType<num>()
          .toSet();
      final porcentaje = porcentajes.length == 1 ? porcentajes.single : null;
      const etiquetas = {
        'presente': 'Presente',
        'falta': 'Falta',
        'retardo': 'Retardo',
        'justificada': 'Justificada',
      };
      const colores = {
        'presente': _verde,
        'falta': _rojo,
        'retardo': _naranja,
        'justificada': _cian,
      };
      return _tarjeta([
        _titulo(g.key),
        const SizedBox(height: 12),
        Text(
          porcentaje == null
              ? 'Porcentaje no disponible'
              : '${porcentaje.toStringAsFixed(1)}% de asistencia',
          style: const TextStyle(
            fontSize: 22,
            fontWeight: FontWeight.w800,
            color: _azul,
          ),
        ),
        if (porcentaje != null) ...[
          const SizedBox(height: 8),
          LinearProgressIndicator(
            value: (porcentaje / 100).clamp(0.0, 1.0).toDouble(),
            color: _azul,
            backgroundColor: const Color(0xFFE0E7FF),
          ),
        ],
        const SizedBox(height: 12),
        Text(
          '${registros.length} registros',
          style: const TextStyle(color: _gris),
        ),
        const Divider(),
        for (final a in registros)
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.event_available_outlined, color: _gris),
            title: Text(_fecha(a['fecha'])),
            trailing: _chip(
              etiquetas[a['estado']] ?? _texto(a['estado']),
              colores[a['estado']] ?? _gris,
            ),
          ),
      ]);
    }).toList();
  }
}

Widget _titulo(String s) => Text(
  s,
  style: const TextStyle(
    fontSize: 20,
    color: _oscuro,
    fontWeight: FontWeight.bold,
  ),
);
Widget _avatar(Map<String, dynamic> p, {bool grande = false}) => CircleAvatar(
  radius: grande ? 35 : 22,
  backgroundColor: const Color(0xFFEEF2FF),
  child: Text(
    _iniciales(p),
    style: TextStyle(
      color: _azul,
      fontWeight: FontWeight.bold,
      fontSize: grande ? 25 : 16,
    ),
  ),
);
Widget _chip(String texto, Color color) => Container(
  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
  decoration: BoxDecoration(
    color: color.withValues(alpha: .10),
    borderRadius: BorderRadius.circular(12),
  ),
  child: Text(
    texto,
    style: TextStyle(color: color, fontWeight: FontWeight.w600),
  ),
);
Widget _tarjeta(List<Widget> children) => Card(
  color: Colors.white,
  elevation: 0,
  margin: const EdgeInsets.only(bottom: 12),
  shape: RoundedRectangleBorder(
    borderRadius: BorderRadius.circular(18),
    side: const BorderSide(color: Color(0xFFE2E8F0)),
  ),
  child: Padding(
    padding: const EdgeInsets.all(18),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: children,
    ),
  ),
);

class _Consulta extends StatefulWidget {
  final Future<List<Map<String, dynamic>>> Function() cargar;
  final String titulo, subtitulo, vacio;
  final List<Widget> Function(List<Map<String, dynamic>>) contenido;
  const _Consulta({
    required this.cargar,
    required this.titulo,
    required this.subtitulo,
    required this.vacio,
    required this.contenido,
  });
  @override
  State<_Consulta> createState() => _ConsultaState();
}

class _ConsultaState extends State<_Consulta> {
  late Future<List<Map<String, dynamic>>> datos;
  @override
  void initState() {
    super.initState();
    datos = widget.cargar();
  }

  void recargar() => setState(() => datos = widget.cargar());
  @override
  Widget build(
    BuildContext context,
  ) => FutureBuilder<List<Map<String, dynamic>>>(
    future: datos,
    builder: (context, snapshot) => Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(18, 18, 12, 8),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _titulo(widget.titulo),
                    Text(
                      widget.subtitulo,
                      style: const TextStyle(color: _gris),
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Actualizar',
                onPressed: snapshot.connectionState == ConnectionState.waiting
                    ? null
                    : recargar,
                icon: const Icon(Icons.refresh_rounded, color: _azul),
              ),
            ],
          ),
        ),
        if (demo)
          const Padding(
            padding: EdgeInsets.all(8),
            child: Text(
              'Datos de demostración',
              style: TextStyle(color: _gris),
            ),
          ),
        Expanded(
          child: snapshot.connectionState == ConnectionState.waiting
              ? const Center(child: CircularProgressIndicator(color: _azul))
              : snapshot.hasError
              ? MensajeError(texto: '${snapshot.error}', reintentar: recargar)
              : ListView(
                  padding: const EdgeInsets.all(16),
                  children: snapshot.data == null || snapshot.data!.isEmpty
                      ? [
                          _tarjeta([Text(widget.vacio)]),
                        ]
                      : widget.contenido(snapshot.data!),
                ),
        ),
      ],
    ),
  );
}

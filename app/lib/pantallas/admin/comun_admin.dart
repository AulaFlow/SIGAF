import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../../widgets/aviso_copia.dart';
import '../../widgets/estado.dart';
import '../examenes/comun_examenes.dart';

/// Lista que se pide por páginas a la API (?desde=<último id>): carga la
/// primera al abrir y "Cargar más" pide la siguiente. [recargar] la reinicia
/// (por ejemplo, al cambiar un filtro o al volver de un formulario).
class ListaPaginada extends StatefulWidget {
  final Future<List<Json>> Function(int desde) cargar;
  final String campoId;
  final Widget Function(BuildContext context, Json fila) fila;
  final Widget vacia;
  final List<Widget> encabezado;

  const ListaPaginada({
    super.key,
    required this.cargar,
    required this.campoId,
    required this.fila,
    required this.vacia,
    this.encabezado = const [],
  });

  @override
  State<ListaPaginada> createState() => ListaPaginadaState();
}

class ListaPaginadaState extends State<ListaPaginada> {
  final filas = <Json>[];
  bool cargando = true;
  bool hayMas = false;
  String? error;

  /// Sube en cada [recargar]. Una respuesta que llega con otro número es de
  /// una carga anterior (por ejemplo, del filtro que ya se cambió) y se ignora:
  /// si no, sus filas se mezclarían con las del filtro nuevo.
  int _carga = 0;

  @override
  void initState() {
    super.initState();
    recargar();
  }

  Future<void> recargar() async {
    _carga++;
    setState(() {
      filas.clear();
      hayMas = false;
    });
    await _siguiente();
  }

  Future<void> _siguiente() async {
    final carga = _carga;
    bool vigente() => mounted && carga == _carga;
    setState(() {
      cargando = true;
      error = null;
    });
    try {
      final desde = filas.isEmpty ? 0 : idDe(filas.last[widget.campoId]);
      final nuevas = await widget.cargar(desde);
      if (!vigente()) return;
      setState(() {
        filas.addAll(nuevas);
        hayMas = nuevas.length >= paginaAdmin;
      });
    } catch (e) {
      if (vigente()) setState(() => error = textoDeError(e));
    } finally {
      if (vigente()) setState(() => cargando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (error != null && filas.isEmpty) {
      return MensajeError(texto: error!, reintentar: recargar);
    }
    return RefreshIndicator(
      onRefresh: recargar,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
        children: [
          ...widget.encabezado,
          if (filas.isEmpty && !cargando) widget.vacia,
          for (final f in filas) ...[
            widget.fila(context, f),
            const SizedBox(height: 10),
          ],
          if (cargando)
            const Padding(
              padding: EdgeInsets.all(16),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (error != null)
            TextButton(
              onPressed: _siguiente,
              child: Text('$error · Reintentar'),
            )
          else if (hayMas)
            OutlinedButton(
              onPressed: _siguiente,
              child: const Text('Cargar más'),
            ),
        ],
      ),
    );
  }
}

/// Filtro de activos: null = todos.
class FiltroActivo extends StatelessWidget {
  final bool? valor;
  final ValueChanged<bool?> alCambiar;
  const FiltroActivo({super.key, required this.valor, required this.alCambiar});

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 12),
    child: SegmentedButton<int>(
      segments: const [
        ButtonSegment(value: 1, label: Text('Activos')),
        ButtonSegment(value: 0, label: Text('De baja')),
        ButtonSegment(value: 2, label: Text('Todos')),
      ],
      selected: {valor == null ? 2 : (valor! ? 1 : 0)},
      onSelectionChanged: (s) => alCambiar(s.first == 2 ? null : s.first == 1),
    ),
  );
}

Widget estadoActivo(dynamic activo) => activo == true
    ? const Etiqueta('Activo', verde, icono: Icons.check_circle_rounded)
    : const Etiqueta('De baja', gris, icono: Icons.block_rounded);

/// Mismas reglas que la API (esquemas/administrador.py), para avisar antes de
/// mandar. La API valida de nuevo: esto solo ahorra un viaje.
String? validarCorreo(String? v) {
  final t = (v ?? '').trim();
  return RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(t) && t.length <= 120
      ? null
      : 'Correo no válido';
}

String? validarContrasena(String? v, {bool opcional = false}) {
  final t = v ?? '';
  if (opcional && t.isEmpty) return null;
  if (t.length < 8) return 'Mínimo 8 caracteres';
  // bcrypt solo usa 72 bytes y la API cuenta bytes, no letras: una "ñ" o una
  // vocal con acento ocupan 2.
  if (utf8.encode(t).length > 72) {
    return 'Máximo 72 bytes (los acentos y la ñ cuentan doble)';
  }
  return null;
}

String? Function(String?) obligatorio(int maximo, {String? patron}) => (v) {
  final t = (v ?? '').trim();
  if (t.isEmpty) return 'Obligatorio';
  if (t.length > maximo) return 'Máximo $maximo caracteres';
  if (patron != null && !RegExp(patron).hasMatch(t)) {
    return 'Solo letras, números y guiones';
  }
  return null;
};

String? Function(String?) entero(int minimo, int maximo) => (v) {
  final n = int.tryParse((v ?? '').trim());
  return n == null || n < minimo || n > maximo
      ? 'Un número de $minimo a $maximo'
      : null;
};

/// Nombre de cada centro académico (id -> clave). La API no tiene una ruta de
/// centros, pero la clave de cada carrera empieza con la de su centro
/// ("CCB-1" -> CCB).
Map<int, String> centrosDeCarreras(List<Json> carreras) => {
  for (final c in carreras)
    idDe(c['centro_academico_id']): '${c['clave']}'.split('-').first,
};

/// "CCB", o "centro 3" si todavía no se sabe su nombre.
String nombreCentro(Map<int, String> centros, dynamic id) =>
    centros[idDe(id)] ?? 'centro $id';

/// Una sola consulta de carreras por repositorio para los nombres de centro.
final _centros = Expando<Future<Map<int, String>>>();

Future<Map<int, String>> centrosAdmin(AdminRepositorio repo) {
  final f = _centros[repo] ??= repo.carreras().then(centrosDeCarreras);
  f.catchError((_) {
    _centros[repo] =
        null; // si falló, la siguiente pantalla lo intenta de nuevo
    return <int, String>{};
  });
  return f;
}

/// Pantallas que muestran el centro: [centro] da su nombre (mientras carga, o
/// si falla, "centro N").
mixin ConCentros<T extends StatefulWidget> on State<T> {
  Map<int, String> centros = const {};

  @override
  void initState() {
    super.initState();
    centrosAdmin(context.read<AdminRepositorio>()).then((c) {
      if (mounted) setState(() => centros = c);
    }, onError: (_) {});
  }

  String centro(dynamic id) => nombreCentro(centros, id);
}

/// Pide confirmación antes de dar de baja (activo pasa a false).
Future<bool> confirmarBaja(BuildContext context, String quien) => confirmar(
  context,
  titulo: 'Dar de baja',
  mensaje:
      '$quien ya no podrá iniciar sesión. No se borra nada y se puede '
      'reactivar después.',
  aceptar: 'Dar de baja',
  icono: Icons.block_rounded,
);

/// Barra superior de los formularios del admin.
AppBar barraAdmin(String titulo) => AppBar(
  title: Text(titulo),
  backgroundColor: Colors.white,
  surfaceTintColor: Colors.white,
);

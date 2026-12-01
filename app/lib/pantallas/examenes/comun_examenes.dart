import 'package:material_ui/material_ui.dart';

const azul = Color(0xFF4F46E5);
const violeta = Color(0xFF9333EA);
const oscuro = Color(0xFF0F172A);
const cian = Color(0xFF0891B2);
const verde = Color(0xFF059669);
const naranja = Color(0xFFEA580C);
const rojo = Color(0xFFDC2626);
const gris = Color(0xFF64748B);
const fondo = Color(0xFFF1F5F9);

DateTime? leerFecha(dynamic valor) =>
    DateTime.tryParse('${valor ?? ''}')?.toLocal();

String _dos(int n) => n.toString().padLeft(2, '0');

String formatoFecha(dynamic valor) {
  final d = valor is DateTime ? valor.toLocal() : leerFecha(valor);
  if (d == null) return '—';
  return '${_dos(d.day)}/${_dos(d.month)}/${d.year} ${_dos(d.hour)}:${_dos(d.minute)}';
}

double? numeroDe(dynamic valor) => double.tryParse('${valor ?? ''}');

String formatoNota(dynamic valor) {
  final n = numeroDe(valor);
  if (n == null) return '—';
  return n == n.roundToDouble() ? n.toStringAsFixed(0) : n.toStringAsFixed(2);
}

Color colorNota(dynamic valor) {
  final n = numeroDe(valor);
  if (n == null) return gris;
  if (n >= 9) return verde;
  if (n >= 8) return azul;
  if (n >= 7) return cian;
  if (n >= 6) return naranja;
  return rojo;
}

String nombreArchivo(dynamic ruta) => '${ruta ?? ''}'.split('/').last;

String tamano(dynamic bytes) {
  final n = numeroDe(bytes);
  if (n == null) return '';
  if (n >= 1048576) return '${(n / 1048576).toStringAsFixed(1)} MB';
  return '${(n / 1024).toStringAsFixed(0)} KB';
}

void avisar(BuildContext context, String texto, {bool error = false}) {
  ScaffoldMessenger.of(context).showSnackBar(
    SnackBar(
      content: Text(texto),
      backgroundColor: error ? rojo : verde,
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
  );
}

Future<bool> confirmar(
  BuildContext context, {
  required String titulo,
  required String mensaje,
  required String aceptar,
  IconData icono = Icons.help_outline_rounded,
}) async {
  final r = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      icon: Icon(icono, color: azul, size: 40),
      title: Text(titulo),
      content: Text(mensaje),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context, false),
          child: const Text('Cancelar'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(context, true),
          child: Text(aceptar),
        ),
      ],
    ),
  );
  return r == true;
}

class Etiqueta extends StatelessWidget {
  final String texto;
  final Color color;
  final IconData? icono;
  const Etiqueta(this.texto, this.color, {super.key, this.icono});

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
    decoration: BoxDecoration(
      color: color.withValues(alpha: 0.1),
      borderRadius: BorderRadius.circular(20),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (icono != null) ...[
          Icon(icono, size: 14, color: color),
          const SizedBox(width: 4),
        ],
        Text(
          texto,
          style: TextStyle(
            color: color,
            fontSize: 12,
            fontWeight: FontWeight.w600,
          ),
        ),
      ],
    ),
  );
}

class Tarjeta extends StatelessWidget {
  final Widget child;
  final VoidCallback? onTap;
  final Color? borde;
  const Tarjeta({super.key, required this.child, this.onTap, this.borde});

  @override
  Widget build(BuildContext context) => Material(
    color: Colors.white,
    borderRadius: BorderRadius.circular(18),
    child: InkWell(
      borderRadius: BorderRadius.circular(18),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.all(18),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: borde ?? const Color(0xFFE2E8F0)),
        ),
        child: child,
      ),
    ),
  );
}

class Titulo extends StatelessWidget {
  final String texto;
  const Titulo(this.texto, {super.key});

  @override
  Widget build(BuildContext context) => Text(
    texto,
    style: const TextStyle(
      color: oscuro,
      fontSize: 18,
      fontWeight: FontWeight.bold,
    ),
  );
}

class Vacio extends StatelessWidget {
  final IconData icono;
  final String texto;
  const Vacio(this.icono, this.texto, {super.key});

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 40),
    child: Column(
      children: [
        Icon(icono, size: 48, color: const Color(0xFF94A3B8)),
        const SizedBox(height: 10),
        Text(
          texto,
          textAlign: TextAlign.center,
          style: const TextStyle(color: gris),
        ),
      ],
    ),
  );
}

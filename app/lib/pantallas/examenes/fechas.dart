import 'package:material_ui/material_ui.dart';

import 'comun_examenes.dart';

// Cierre por defecto del examen (#93).
const duracionPorDefecto = Duration(hours: 1);

String fechaParaApi(DateTime d) => d.toUtc().toIso8601String();

String? validarVentana(DateTime? abre, DateTime? cierra, DateTime ahora) {
  if (abre == null || cierra == null) {
    return 'Elige cuándo abre y cuándo cierra el examen';
  }
  final fechas = 'abre ${formatoFecha(abre)}, cierra ${formatoFecha(cierra)}';
  if (!cierra.isAfter(abre)) {
    return 'El cierre debe ser después de la apertura ($fechas)';
  }
  if (!cierra.isAfter(ahora)) {
    return 'El examen ya habría cerrado ($fechas); elige un cierre posterior a ahora';
  }
  return null;
}

String? validarLimite(DateTime limite, DateTime ahora) => limite.isAfter(ahora)
    ? null
    : 'La fecha límite (${formatoFecha(limite)}) ya pasó; elige una posterior a ahora';

Future<TimeOfDay?> elegirHora24(BuildContext context, TimeOfDay inicial) =>
    showTimePicker(
      context: context,
      initialTime: inicial,
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(alwaysUse24HourFormat: true),
        child: child!,
      ),
    );

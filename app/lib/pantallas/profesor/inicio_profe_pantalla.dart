import '../avisos_sesion_pantalla.dart';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/profesor_repositorio.dart';
import '../../servicios/sesion.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import '../mensajes/conversaciones_pantalla.dart';
import 'comun_profe.dart';
import 'grupo_pantalla.dart';

/// Inicio del profesor: sus grupos. Desde aquí entra a cada grupo, a sus
/// mensajes o cierra sesión.
class InicioProfePantalla extends StatefulWidget {
  const InicioProfePantalla({super.key});

  @override
  State<InicioProfePantalla> createState() => _InicioProfeState();
}

class _InicioProfeState extends State<InicioProfePantalla> {
  late Future<List<Json>> futuro;

  @override
  void initState() {
    super.initState();
    futuro = context.read<ProfesorRepositorio>().misGrupos();
  }

  void recargar() => setState(() {
    futuro = context.read<ProfesorRepositorio>().misGrupos();
  });

  Future<void> salir() async {
    final ok = await confirmar(
      context,
      titulo: 'Cerrar sesión',
      mensaje: '¿Estás seguro de que deseas salir de SIGAF?',
      aceptar: 'Cerrar sesión',
      icono: Icons.logout_rounded,
    );
    if (!ok || !mounted) return;
    await context.read<Sesion>().salir();
  }

  Widget tarjeta(Json g) => Tarjeta(
    onTap: () async {
      await Navigator.of(context)
          .push(MaterialPageRoute(builder: (_) => GrupoPantalla(grupo: g)));
      if (mounted) recargar();
    },
    child: Row(
      children: [
        const Icon(Icons.groups_rounded, color: azul, size: 32),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${g['materia']}',
                style: const TextStyle(
                  color: oscuro,
                  fontWeight: FontWeight.bold,
                  fontSize: 16,
                ),
              ),
              Text(
                'Grupo ${g['clave']} · ${g['periodo']}',
                style: const TextStyle(color: gris),
              ),
              const SizedBox(height: 6),
              Etiqueta(
                '${g['inscritos']} de ${g['cupo']} inscritos',
                cian,
                icono: Icons.person_rounded,
              ),
            ],
          ),
        ),
        const Icon(Icons.chevron_right_rounded, color: gris),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: fondo,
    appBar: AppBar(
      title: const Text('Mis grupos'),
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.white,
      actions: [
        TextButton.icon(
          onPressed: () => Navigator.of(context).push(
            MaterialPageRoute(builder: (_) => const AvisosSesionPantalla()),
          ),
          icon: const Icon(Icons.campaign_outlined),
          label: const Text('Avisos'),
        ),
        IconButton(
          tooltip: 'Mensajes',
          onPressed: () => Navigator.of(context).push(
            MaterialPageRoute(
              builder: (_) => const ConversacionesPantalla(conScaffold: true),
            ),
          ),
          icon: const Icon(Icons.forum_rounded),
        ),
        IconButton(
          tooltip: 'Cerrar sesión',
          onPressed: salir,
          icon: const Icon(Icons.logout_rounded),
        ),
      ],
    ),
    body: ConAvisoCopia(
      child: Cargar<List<Json>>(
        futuro: futuro,
        reintentar: recargar,
        builder: (context, grupos) => RefreshIndicator(
          onRefresh: () async {
            recargar();
            try {
              await futuro;
            } catch (_) {}
          },
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.all(16),
            children: [
              if (grupos.isEmpty)
                const Vacio(Icons.groups_outlined, 'No tienes grupos asignados')
              else
                for (final g in grupos) ...[
                  tarjeta(g),
                  const SizedBox(height: 12),
                ],
            ],
          ),
        ),
      ),
    ),
  );
}

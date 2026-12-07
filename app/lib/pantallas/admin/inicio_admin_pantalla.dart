import '../avisos_sesion_pantalla.dart';

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../repositorios/admin_repositorio.dart';
import '../../servicios/api_cliente.dart';
import '../../servicios/sesion.dart';
import '../../widgets/aviso_copia.dart';
import '../examenes/comun_examenes.dart';
import 'alumnos_admin_tab.dart';
import 'catalogos_tab.dart';
import 'grupos_admin_tab.dart';
import 'profesores_admin_tab.dart';

/// Inicio del administrador: alumnos, profesores, grupos y catálogos.
class InicioAdminPantalla extends StatefulWidget {
  const InicioAdminPantalla({super.key});

  @override
  State<InicioAdminPantalla> createState() => _InicioAdminState();
}

class _InicioAdminState extends State<InicioAdminPantalla> {
  int seccion = 0;
  late Future<ApiError?> acceso;

  static const titulos = ['Alumnos', 'Profesores', 'Grupos', 'Catálogos'];

  @override
  void initState() {
    super.initState();
    acceso = revisarAcceso();
  }

  /// Por Funnel (#90) el HAProxy niega /api/admin: se revisa antes de abrir las
  /// pestañas para no mostrar formularios vacíos. Otro error lo muestra cada pestaña.
  Future<ApiError?> revisarAcceso() async {
    try {
      await context.read<AdminRepositorio>().carreras();
      return null;
    } on ApiError catch (e) {
      return e.codigo == codigoAdminSoloTailnet ? e : null;
    }
  }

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

  @override
  Widget build(BuildContext context) => FutureBuilder<ApiError?>(
    future: acceso,
    builder: (context, snap) {
      if (snap.connectionState != ConnectionState.done) {
        return const Scaffold(
          backgroundColor: fondo,
          body: Center(child: CircularProgressIndicator()),
        );
      }
      final bloqueo = snap.data;
      return bloqueo == null ? principal() : bloqueado(bloqueo);
    },
  );

  AppBar barra(String titulo, {bool mostrarAvisos = false}) => AppBar(
    title: Text(titulo),
    backgroundColor: Colors.white,
    surfaceTintColor: Colors.white,
    actions: [
      if (mostrarAvisos)
        TextButton.icon(
          onPressed: () => Navigator.of(context).push(
            MaterialPageRoute(builder: (_) => const AvisosSesionPantalla()),
          ),
          icon: const Icon(Icons.campaign_outlined),
          label: const Text('Avisos'),
        ),
      IconButton(
        tooltip: 'Cerrar sesión',
        onPressed: salir,
        icon: const Icon(Icons.logout_rounded),
      ),
    ],
  );

  Widget bloqueado(ApiError e) => Scaffold(
    backgroundColor: fondo,
    appBar: barra('Administración'),
    body: Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.lock_outline_rounded, size: 48),
            const SizedBox(height: 16),
            Text(
              e.mensaje,
              key: const Key('admin-bloqueado'),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: () => setState(() {
                acceso = revisarAcceso();
              }),
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('Reintentar'),
            ),
          ],
        ),
      ),
    ),
  );

  Widget principal() => Scaffold(
    backgroundColor: fondo,
    appBar: barra('Administración · ${titulos[seccion]}', mostrarAvisos: true),
    body: ConAvisoCopia(
      child: IndexedStack(
        index: seccion,
        children: const [
          AlumnosAdminTab(),
          ProfesoresAdminTab(),
          GruposAdminTab(),
          CatalogosTab(),
        ],
      ),
    ),
    bottomNavigationBar: NavigationBar(
      selectedIndex: seccion,
      onDestinationSelected: (i) => setState(() => seccion = i),
      destinations: const [
        NavigationDestination(
          icon: Icon(Icons.school_rounded),
          label: 'Alumnos',
        ),
        NavigationDestination(
          icon: Icon(Icons.badge_rounded),
          label: 'Profesores',
        ),
        NavigationDestination(
          icon: Icon(Icons.groups_rounded),
          label: 'Grupos',
        ),
        NavigationDestination(
          icon: Icon(Icons.menu_book_rounded),
          label: 'Catálogos',
        ),
      ],
    ),
  );
}

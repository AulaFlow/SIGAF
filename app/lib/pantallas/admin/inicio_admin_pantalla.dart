import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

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

  static const titulos = ['Alumnos', 'Profesores', 'Grupos', 'Catálogos'];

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
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: fondo,
    appBar: AppBar(
      title: Text('Administración · ${titulos[seccion]}'),
      backgroundColor: Colors.white,
      surfaceTintColor: Colors.white,
      actions: [
        IconButton(
          tooltip: 'Cerrar sesión',
          onPressed: salir,
          icon: const Icon(Icons.logout_rounded),
        ),
      ],
    ),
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

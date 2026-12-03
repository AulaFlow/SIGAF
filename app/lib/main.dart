import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'config.dart';
import 'servicios/api_cliente.dart';
import 'servicios/almacen_local.dart';
import 'servicios/sesion.dart';
import 'repositorios/alumno_repositorio.dart';
import 'repositorios/alumno_repo_api.dart';
import 'repositorios/alumno_repo_falso.dart';
import 'repositorios/examenes_repositorio.dart';
import 'repositorios/examenes_repo_api.dart';
import 'repositorios/examenes_repo_falso.dart';
import 'repositorios/mensajes_repositorio.dart';
import 'repositorios/mensajes_repo_api.dart';
import 'repositorios/mensajes_repo_falso.dart';
import 'repositorios/admin_repositorio.dart';
import 'repositorios/admin_repo_api.dart';
import 'repositorios/admin_repo_falso.dart';
import 'repositorios/profesor_repositorio.dart';
import 'repositorios/profesor_repo_api.dart';
import 'repositorios/profesor_repo_falso.dart';
import 'pantallas/login_pantalla.dart';
import 'pantallas/inicio_pantalla.dart';
import 'pantallas/profesor/inicio_profe_pantalla.dart';
import 'pantallas/admin/inicio_admin_pantalla.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final api = ApiCliente();
  final local = AlmacenLocal();
  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => Sesion(api, local)..restaurar()),
        Provider<AlumnoRepositorio>(
          create: (_) => demo ? AlumnoRepoFalso() : AlumnoRepoApi(api, local),
        ),
        Provider<ExamenesRepositorio>(
          create: (_) => demo ? ExamenesRepoFalso() : ExamenesRepoApi(api),
        ),
        Provider<AdminRepositorio>(
          create: (_) => demo ? AdminRepoFalso() : AdminRepoApi(api),
        ),
        Provider<ProfesorRepositorio>(
          create: (_) => demo ? ProfesorRepoFalso() : ProfesorRepoApi(api),
        ),
        Provider<MensajesRepositorio>(
          create: (c) => demo
              ? MensajesRepoFalso(() => c.read<Sesion>().rol ?? 'alumno')
              : MensajesRepoApi(api),
        ),
      ],
      child: const SigafApp(),
    ),
  );
}

class SigafApp extends StatelessWidget {
  const SigafApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    title: 'SIGAF',
    theme: ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff173c68)),
      inputDecorationTheme: const InputDecorationTheme(
        border: OutlineInputBorder(),
      ),
      scaffoldBackgroundColor: const Color(0xfff4f6fa),
    ),
    // Barra de "dato de la copia" (D20) arriba de cualquier pantalla.
    builder: (context, child) => Column(
      children: [
        ValueListenableBuilder<String?>(
          valueListenable: ApiCliente.avisoCopia,
          builder: (_, aviso, _) => aviso == null
              ? const SizedBox.shrink()
              : Material(
                  color: const Color(0xfffff3cd),
                  child: SafeArea(
                    bottom: false,
                    child: ListTile(
                      dense: true,
                      leading: const Icon(Icons.history),
                      title: Text(aviso),
                    ),
                  ),
                ),
        ),
        Expanded(child: child ?? const SizedBox.shrink()),
      ],
    ),
    home: Consumer<Sesion>(
      builder: (_, s, _) => !s.lista
          ? const Scaffold(body: Center(child: CircularProgressIndicator()))
          : !s.activa
          ? const LoginPantalla()
          : s.rol == 'profesor'
          ? const InicioProfePantalla()
          : s.rol == 'administrador'
          ? const InicioAdminPantalla()
          : const InicioPantalla(),
    ),
  );
}

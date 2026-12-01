import 'package:material_ui/material_ui.dart';

import '../examenes/comun_examenes.dart';
import '../lista_pantalla.dart';
import 'entregas_pantalla.dart';

/// Pestaña "Tareas" del alumno: las pendientes y las que ya entregó.
class TareasPantalla extends StatelessWidget {
  const TareasPantalla({super.key});

  @override
  Widget build(BuildContext context) => DefaultTabController(
    length: 2,
    child: Column(
      children: [
        Container(
          color: Colors.white,
          child: const TabBar(
            labelColor: azul,
            unselectedLabelColor: gris,
            indicatorColor: azul,
            tabs: [
              Tab(icon: Icon(Icons.assignment_rounded), text: 'Pendientes'),
              Tab(icon: Icon(Icons.task_alt_rounded), text: 'Entregadas'),
            ],
          ),
        ),
        const Expanded(
          child: TabBarView(
            children: [
              ListaPantalla(boleta: false),
              EntregasPantalla(),
            ],
          ),
        ),
      ],
    ),
  );
}

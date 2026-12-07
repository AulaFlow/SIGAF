import 'package:material_ui/material_ui.dart';

import '../repositorios/alumno_repositorio.dart';
import '../repositorios/avisos_repositorio.dart';
import '../servicios/api_cliente.dart';
import '../widgets/aviso_copia.dart';

String _fecha(dynamic valor) {
  final d = DateTime.tryParse('${valor ?? ''}')?.toLocal();
  if (d == null) return 'Fecha no disponible';
  String dos(int n) => n.toString().padLeft(2, '0');
  return '${dos(d.day)}/${dos(d.month)}/${d.year} · ${dos(d.hour)}:${dos(d.minute)}';
}

class AvisosPantalla extends StatefulWidget {
  final AvisosRepositorio repositorio;
  final String rol;
  const AvisosPantalla({
    super.key,
    required this.repositorio,
    required this.rol,
  });

  @override
  State<AvisosPantalla> createState() => _AvisosPantallaState();
}

class _AvisosPantallaState extends State<AvisosPantalla> {
  late Future<Resultado> _futuro;
  bool _abriendo = false;

  @override
  void initState() {
    super.initState();
    _futuro = widget.repositorio.listar();
  }

  @override
  void didUpdateWidget(covariant AvisosPantalla oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.repositorio != widget.repositorio ||
        oldWidget.rol != widget.rol) {
      _futuro = widget.repositorio.listar();
    }
  }

  void _recargar() {
    final futuro = widget.repositorio.listar();
    setState(() {
      _futuro = futuro;
    });
  }

  Future<void> _detalle(AvisoJson a) => showDialog<void>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text('${a['titulo'] ?? ''}'),
      content: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('${a['origen']} · ${a['autor']}'),
            Text(_fecha(a['publicado_en'])),
            const SizedBox(height: 16),
            SelectableText('${a['cuerpo'] ?? ''}'),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cerrar'),
        ),
      ],
    ),
  );

  Future<void> _publicar() async {
    if (_abriendo || !puedePublicarAvisos(widget.rol)) return;
    setState(() => _abriendo = true);
    try {
      final grupos = widget.rol == 'profesor'
          ? await widget.repositorio.grupos()
          : <AvisoJson>[];
      if (!mounted) return;
      if (widget.rol == 'profesor' && grupos.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('No tienes grupos disponibles')),
        );
        return;
      }
      final creado = await showDialog<bool>(
        context: context,
        barrierDismissible: false,
        builder: (_) => _PublicarDialogo(
          repo: widget.repositorio,
          rol: widget.rol,
          grupos: grupos,
        ),
      );
      if (mounted && creado == true) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('Aviso publicado')));
        _recargar();
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(textoDeError(e))));
      }
    } finally {
      if (mounted) setState(() => _abriendo = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFF1F5F9),
    appBar: AppBar(
      title: const Text('Avisos'),
      actions: [
        IconButton(
          tooltip: 'Actualizar avisos',
          onPressed: _recargar,
          icon: const Icon(Icons.refresh),
        ),
      ],
    ),
    body: ConAvisoCopia(
      child: FutureBuilder<Resultado>(
        future: _futuro,
        builder: (context, s) {
          if (s.connectionState != ConnectionState.done) {
            return const Center(child: CircularProgressIndicator());
          }
          if (s.hasError) {
            return Center(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(textoDeError(s.error!), textAlign: TextAlign.center),
                    TextButton(
                      onPressed: _recargar,
                      child: const Text('Reintentar'),
                    ),
                  ],
                ),
              ),
            );
          }
          final resultado = s.data!;
          return Column(
            children: [
              if (resultado.offline)
                Material(
                  color: const Color(0xFFFFEDD5),
                  child: ListTile(
                    leading: const Icon(Icons.cloud_off),
                    title: const Text('Sin conexión: datos guardados'),
                    subtitle: resultado.fecha == null
                        ? null
                        : Text('Actualizado: ${_fecha(resultado.fecha)}'),
                  ),
                ),
              Expanded(
                child: resultado.items.isEmpty
                    ? const Center(child: Text('No hay avisos disponibles'))
                    : ListView.separated(
                        padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
                        itemCount: resultado.items.length,
                        separatorBuilder: (_, _) => const SizedBox(height: 10),
                        itemBuilder: (context, i) {
                          final a = resultado.items[i];
                          return Card(
                            child: ListTile(
                              leading: const Icon(
                                Icons.campaign_outlined,
                                color: Color(0xFF4F46E5),
                              ),
                              title: Text(
                                '${a['titulo']}',
                                style: const TextStyle(
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                              subtitle: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text('${a['origen']}'),
                                  Text(
                                    '${a['autor']} · ${_fecha(a['publicado_en'])}',
                                  ),
                                ],
                              ),
                              trailing: const Icon(Icons.chevron_right),
                              onTap: () => _detalle(a),
                            ),
                          );
                        },
                      ),
              ),
            ],
          );
        },
      ),
    ),
    floatingActionButton: puedePublicarAvisos(widget.rol)
        ? FloatingActionButton.extended(
            onPressed: _abriendo ? null : _publicar,
            icon: const Icon(Icons.add),
            label: const Text('Publicar aviso'),
          )
        : null,
  );
}

class _PublicarDialogo extends StatefulWidget {
  final AvisosRepositorio repo;
  final String rol;
  final List<AvisoJson> grupos;
  const _PublicarDialogo({
    required this.repo,
    required this.rol,
    required this.grupos,
  });
  @override
  State<_PublicarDialogo> createState() => _PublicarDialogoState();
}

class _PublicarDialogoState extends State<_PublicarDialogo> {
  final _form = GlobalKey<FormState>();
  final _titulo = TextEditingController();
  final _cuerpo = TextEditingController();
  int? _grupo;
  bool _guardando = false;
  String? _error;
  Map<String, String> _campos = {};

  @override
  void dispose() {
    _titulo.dispose();
    _cuerpo.dispose();
    super.dispose();
  }

  String? _validar(String? v, int max) {
    final n = (v ?? '').trim().runes.length;
    if (n == 0) return 'Campo obligatorio';
    if (n > max) return 'Máximo $max caracteres';
    return null;
  }

  Future<void> _guardar() async {
    if (_guardando || !_form.currentState!.validate()) return;
    setState(() {
      _guardando = true;
      _error = null;
      _campos = {};
    });
    try {
      await widget.repo.publicar(
        titulo: _titulo.text,
        cuerpo: _cuerpo.text,
        grupoId: _grupo,
      );
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          _guardando = false;
          _error = textoDeError(e);
          if (e is ApiError) _campos = e.campos;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_guardando,
    child: AlertDialog(
      title: Text(
        widget.rol == 'profesor' ? 'Aviso para grupo' : 'Aviso general',
      ),
      content: SizedBox(
        width: 480,
        child: SingleChildScrollView(
          child: Form(
            key: _form,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (widget.rol == 'profesor')
                  DropdownButtonFormField<int>(
                    initialValue: _grupo,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Grupo'),
                    items: [
                      for (final g in widget.grupos)
                        if (int.tryParse('${g['grupo_id']}') != null)
                          DropdownMenuItem(
                            value: int.parse('${g['grupo_id']}'),
                            child: Text(
                              '${g['materia'] ?? g['nombre_materia'] ?? 'Grupo'} · ${g['clave'] ?? g['grupo'] ?? g['nombre'] ?? g['grupo_id']}',
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                    ],
                    onChanged: _guardando
                        ? null
                        : (v) => setState(() => _grupo = v),
                    validator: (v) => v == null ? 'Selecciona un grupo' : null,
                  ),
                TextFormField(
                  key: const Key('aviso-titulo'),
                  controller: _titulo,
                  enabled: !_guardando,
                  maxLength: 150,
                  decoration: InputDecoration(
                    labelText: 'Título',
                    errorText: _campos['titulo'],
                  ),
                  validator: (v) => _validar(v, 150),
                ),
                TextFormField(
                  key: const Key('aviso-cuerpo'),
                  controller: _cuerpo,
                  enabled: !_guardando,
                  maxLength: 4000,
                  minLines: 3,
                  maxLines: 6,
                  decoration: InputDecoration(
                    labelText: 'Cuerpo',
                    errorText: _campos['cuerpo'],
                  ),
                  validator: (v) => _validar(v, 4000),
                ),
                if (_error != null)
                  Text(
                    _error!,
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.error,
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _guardando ? null : () => Navigator.pop(context),
          child: const Text('Cancelar'),
        ),
        FilledButton(
          onPressed: _guardando ? null : _guardar,
          child: Text(_guardando ? 'Publicando...' : 'Publicar'),
        ),
      ],
    ),
  );
}

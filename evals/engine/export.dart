// Runs the old on-device engine without the app. Started by evals/export_engine.py.
// Notes come in as JSON on stdin, answers go out as JSON on stdout.
import 'dart:convert';
import 'dart:io';

import 'package:note_mind/core/ai/engine/tools.dart';

Future<void> main() async {
  final notes = jsonDecode(await utf8.decodeStream(stdin)) as List<dynamic>;
  final answers = {
    for (final note in notes.cast<Map<String, dynamic>>())
      note['id'] as String: {
        'summary': summarize(note['text'] as String),
        'action_items': actionItems(note['text'] as String),
      },
  };
  stdout.add(utf8.encode(const JsonEncoder.withIndent('  ').convert(answers)));
}

// mirror_main.dart — отдельная точка входа для зеркала (ТЗ v0.1, п.3)
// Запуск: flutter run -d windows -t lib\mirror_main.dart
// main.dart не трогаем — чат продолжает работать как раньше.

import 'package:flutter/material.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'mirror_screen.dart';

void main() {
  // Десктоп/Windows: ffi-драйвер для SQLite.
  // Под Android вместо этого — пакет sqflite.
  databaseFactory = databaseFactoryFfi;
  runApp(const MaterialApp(home: MirrorScreen()));
}

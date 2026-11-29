import 'package:flutter_test/flutter_test.dart';

import 'package:llm_chat/main.dart';

void main() {
  testWidgets('Приложение запускается без падений', (tester) async {
    await tester.pumpWidget(const MyApp());
    await tester.pumpAndSettle();
  });
}

import 'package:daymark_mobile/main.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('only root HTTPS endpoints are accepted', () {
    expect(
      parseEndpoint(' https://example.net:8443 '),
      Uri.parse('https://example.net:8443/'),
    );
    for (final address in [
      'http://example.net',
      'https://user@example.net',
      'https://example.net/settings',
      'https://example.net/?token=value',
      'https://example.net/#today',
      '',
    ]) {
      expect(parseEndpoint(address), isNull, reason: address);
    }
  });

  test('embedded top-level navigation stays within the configured origin', () {
    final endpoint = Uri.parse('https://planner.example.net/');
    expect(
      isWorkspaceNavigation(endpoint, 'https://planner.example.net/#study'),
      isTrue,
    );
    expect(
      isWorkspaceNavigation(endpoint, 'https://planner.example.net.evil.test/'),
      isFalse,
    );
    expect(
      isWorkspaceNavigation(endpoint, 'https://planner.example.net:444/'),
      isFalse,
    );
    expect(
      isWorkspaceNavigation(endpoint, 'http://planner.example.net/'),
      isFalse,
    );
  });

  testWidgets('setup rejects invalid addresses and passes the verified one', (
    tester,
  ) async {
    Uri? connected;
    await tester.pumpWidget(
      MaterialApp(
        home: ConnectionScreen(onConnect: (uri) async => connected = uri),
      ),
    );
    final input = find.byType(TextFormField);
    await tester.enterText(input, 'http://planner.example.net');
    await tester.tap(find.text('Connect'));
    await tester.pump();
    expect(find.text('Enter an HTTPS server address.'), findsOneWidget);
    expect(connected, isNull);
    await tester.enterText(input, 'https://planner.example.net');
    await tester.tap(find.text('Connect'));
    await tester.pump();
    expect(connected.toString(), 'https://planner.example.net/');
  });

  testWidgets(
    'validation waits for submit, revalidates on edit, and clears when valid',
    (tester) async {
      Uri? connected;
      await tester.pumpWidget(
        MaterialApp(
          home: ConnectionScreen(onConnect: (uri) async => connected = uri),
        ),
      );
      final input = find.byType(TextFormField);

      // 1. Initial typing shows no premature validation error.
      await tester.enterText(input, 'http://planner');
      await tester.pump();
      expect(find.text('Enter an HTTPS server address.'), findsNothing);
      expect(connected, isNull);

      // 2. Invalid submission reveals the validation error and rejects connect.
      await tester.tap(find.text('Connect'));
      await tester.pump();
      expect(find.text('Enter an HTTPS server address.'), findsOneWidget);
      expect(connected, isNull);

      // 3. Editing to a valid HTTPS address clears the error without submitting.
      await tester.enterText(input, 'https://planner.example.net:8443');
      await tester.pump();
      expect(find.text('Enter an HTTPS server address.'), findsNothing);
      expect(connected, isNull);

      // 4. Editing back to an invalid address re-shows the error and still rejects Connect.
      await tester.enterText(input, 'https://planner.example.net/settings');
      await tester.pump();
      expect(find.text('Enter an HTTPS server address.'), findsOneWidget);
      await tester.tap(find.text('Connect'));
      await tester.pump();
      expect(find.text('Enter an HTTPS server address.'), findsOneWidget);
      expect(connected, isNull);

      // 5. Editing back to a valid address clears it, and submitting invokes onConnect normalized.
      await tester.enterText(input, ' https://planner.example.net:8443 ');
      await tester.pump();
      expect(find.text('Enter an HTTPS server address.'), findsNothing);
      await tester.tap(find.text('Connect'));
      await tester.pump();
      expect(connected, Uri.parse('https://planner.example.net:8443/'));
    },
  );
}

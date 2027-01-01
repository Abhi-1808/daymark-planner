import 'package:daymark_mobile/main.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher_platform_interface/link.dart';
import 'package:url_launcher_platform_interface/url_launcher_platform_interface.dart';
import 'package:webview_flutter/webview_flutter.dart';
import 'package:webview_flutter_platform_interface/webview_flutter_platform_interface.dart';

class _FakeWebViewPlatform extends WebViewPlatform {
  String? initialUrl = 'https://planner.example.net/';
  bool canGoBackValue = false;

  final List<Uri> loadRequests = <Uri>[];
  int controllerCreations = 0;
  int webViewWidgetCreations = 0;
  int reloadCalls = 0;
  int goBackCalls = 0;

  PageEventCallback? onPageStarted;
  PageEventCallback? onPageFinished;
  WebResourceErrorCallback? onWebResourceError;
  NavigationRequestCallback? onNavigationRequest;
  UrlChangeCallback? onUrlChange;

  void resetCounts() {
    loadRequests.clear();
    reloadCalls = 0;
    goBackCalls = 0;
  }

  @override
  PlatformWebViewController createPlatformWebViewController(
    PlatformWebViewControllerCreationParams params,
  ) {
    controllerCreations += 1;
    return _FakeWebViewController(params, this);
  }

  @override
  PlatformNavigationDelegate createPlatformNavigationDelegate(
    PlatformNavigationDelegateCreationParams params,
  ) => _FakeNavigationDelegate(params, this);

  @override
  PlatformWebViewWidget createPlatformWebViewWidget(
    PlatformWebViewWidgetCreationParams params,
  ) {
    webViewWidgetCreations += 1;
    return _FakeWebViewWidget(params);
  }
}

class _FakeWebViewController extends PlatformWebViewController {
  _FakeWebViewController(super.params, this._platform) : super.implementation();

  final _FakeWebViewPlatform _platform;

  @override
  Future<void> setJavaScriptMode(JavaScriptMode javaScriptMode) async {}

  @override
  Future<void> setPlatformNavigationDelegate(
    PlatformNavigationDelegate handler,
  ) async {}

  @override
  Future<void> loadRequest(LoadRequestParams params) async {
    _platform.loadRequests.add(params.uri);
  }

  @override
  Future<void> reload() async {
    _platform.reloadCalls += 1;
  }

  @override
  Future<String?> currentUrl() async => _platform.initialUrl;

  @override
  Future<bool> canGoBack() async => _platform.canGoBackValue;

  @override
  Future<void> goBack() async {
    _platform.goBackCalls += 1;
  }
}

class _FakeNavigationDelegate extends PlatformNavigationDelegate {
  _FakeNavigationDelegate(super.params, this._platform)
    : super.implementation();

  final _FakeWebViewPlatform _platform;

  @override
  Future<void> setOnPageStarted(PageEventCallback onPageStarted) async {
    _platform.onPageStarted = onPageStarted;
  }

  @override
  Future<void> setOnPageFinished(PageEventCallback onPageFinished) async {
    _platform.onPageFinished = onPageFinished;
  }

  @override
  Future<void> setOnWebResourceError(
    WebResourceErrorCallback onWebResourceError,
  ) async {
    _platform.onWebResourceError = onWebResourceError;
  }

  @override
  Future<void> setOnNavigationRequest(
    NavigationRequestCallback onNavigationRequest,
  ) async {
    _platform.onNavigationRequest = onNavigationRequest;
  }

  @override
  Future<void> setOnUrlChange(UrlChangeCallback onUrlChange) async {
    _platform.onUrlChange = onUrlChange;
  }
}

class _FakeWebViewWidget extends PlatformWebViewWidget {
  _FakeWebViewWidget(super.params) : super.implementation();

  @override
  Widget build(BuildContext context) =>
      const ColoredBox(color: Colors.transparent);
}

class _FakeUrlLauncher extends UrlLauncherPlatform {
  bool result = true;
  bool shouldThrow = false;
  final List<(String, LaunchOptions)> launched = <(String, LaunchOptions)>[];

  @override
  LinkDelegate? get linkDelegate => null;

  @override
  Future<bool> launchUrl(String url, LaunchOptions options) async {
    launched.add((url, options));
    if (shouldThrow) throw PlatformException(code: 'NO_BROWSER');
    return result;
  }
}

void main() {
  late _FakeWebViewPlatform webView;
  late _FakeUrlLauncher urlLauncher;
  late WebViewPlatform? originalWebView;
  late UrlLauncherPlatform originalUrlLauncher;

  final endpoint = Uri.parse('https://planner.example.net/');

  setUp(() {
    originalWebView = WebViewPlatform.instance;
    originalUrlLauncher = UrlLauncherPlatform.instance;
    webView = _FakeWebViewPlatform();
    urlLauncher = _FakeUrlLauncher();
    WebViewPlatform.instance = webView;
    UrlLauncherPlatform.instance = urlLauncher;
  });

  tearDown(() {
    // WebViewPlatform.instance asserts non-null, so restore it whenever a
    // platform implementation was registered prior to the test.
    if (originalWebView != null) {
      WebViewPlatform.instance = originalWebView!;
    }
    UrlLauncherPlatform.instance = originalUrlLauncher;
  });

  testWidgets('main-frame error shows overlay and Retry reloads or loads root', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: WorkspaceScreen(endpoint: endpoint, changeServer: () {}),
      ),
    );
    await tester.pump();
    expect(webView.loadRequests, [endpoint]);

    // Subframe errors must not obscure the workspace.
    webView.onWebResourceError!(
      const WebResourceError(
        errorCode: -2,
        description: 'subframe',
        isForMainFrame: false,
      ),
    );
    await tester.pump();
    expect(find.text('Could not reach your Daymark server.'), findsNothing);

    // Main-frame error reveals the overlay.
    webView.onWebResourceError!(
      const WebResourceError(
        errorCode: -2,
        description: 'host lookup',
        isForMainFrame: true,
      ),
    );
    await tester.pump();
    expect(find.text('Could not reach your Daymark server.'), findsOneWidget);

    // Same-origin currentUrl triggers reload().
    webView.resetCounts();
    webView.initialUrl = 'https://planner.example.net/#tasks';
    await tester.tap(find.text('Retry'));
    await tester.pump();
    expect(webView.reloadCalls, 1);
    expect(webView.loadRequests, isEmpty);

    // Off-origin currentUrl falls back to loadRequest(endpoint).
    webView.onWebResourceError!(
      const WebResourceError(
        errorCode: -2,
        description: 'host lookup',
        isForMainFrame: true,
      ),
    );
    await tester.pump();
    webView.resetCounts();
    webView.initialUrl = 'chrome-error://chromewebdata/';
    await tester.tap(find.text('Retry'));
    await tester.pump();
    expect(webView.reloadCalls, 0);
    expect(webView.loadRequests, [endpoint]);
  });

  testWidgets('Reload menu item reloads current origin or falls back to root', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: WorkspaceScreen(endpoint: endpoint, changeServer: () {}),
      ),
    );
    await tester.pump();
    webView.resetCounts();

    webView.initialUrl = 'https://planner.example.net/#study';
    webView.onPageFinished!('https://planner.example.net/#study');
    await tester.pump();
    await tester.tap(find.byTooltip('Workspace options'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Reload'));
    await tester.pump();
    await tester.pump();
    expect(webView.reloadCalls, 1);

    webView.onPageFinished!('https://planner.example.net/#study');
    await tester.pump();
    webView.initialUrl = null;
    await tester.tap(find.byTooltip('Workspace options'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Reload'));
    await tester.pump();
    await tester.pump();
    expect(webView.loadRequests, [endpoint]);
  });

  testWidgets('external navigation is blocked and browser handoff handles errors', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: WorkspaceScreen(endpoint: endpoint, changeServer: () {}),
      ),
    );
    await tester.pump();

    // Same-origin main frame and cross-origin subframe stay allowed.
    expect(
      await webView.onNavigationRequest!(
        const NavigationRequest(
          url: 'https://planner.example.net/#calendar',
          isMainFrame: true,
        ),
      ),
      NavigationDecision.navigate,
    );
    expect(
      await webView.onNavigationRequest!(
        const NavigationRequest(
          url: 'https://accounts.google.com/o/oauth2/auth',
          isMainFrame: false,
        ),
      ),
      NavigationDecision.navigate,
    );

    // Cross-origin main frame is prevented and prompts external browser.
    expect(
      await webView.onNavigationRequest!(
        const NavigationRequest(
          url: 'https://accounts.google.com/o/oauth2/auth',
          isMainFrame: true,
        ),
      ),
      NavigationDecision.prevent,
    );
    await tester.pump();
    expect(
      find.text('Use your browser to connect external accounts.'),
      findsOneWidget,
    );
    await tester.pumpAndSettle();

    // Snackbar action opens the workspace root in the external browser.
    await tester.tap(find.text('Open Daymark'));
    await tester.pumpAndSettle();
    expect(urlLauncher.launched.length, 1);
    expect(urlLauncher.launched.single.$1, endpoint.toString());
    expect(
      urlLauncher.launched.single.$2.mode,
      PreferredLaunchMode.externalApplication,
    );

    // Menu handoff reports failure cleanly when launcher returns false or throws.
    urlLauncher.result = false;
    await tester.tap(find.byTooltip('Workspace options'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Open in browser'));
    await tester.pumpAndSettle();
    expect(find.text('Could not open a browser.'), findsOneWidget);
    ScaffoldMessenger.of(
      tester.element(find.byType(WorkspaceScreen)),
    ).clearSnackBars();
    await tester.pumpAndSettle();

    urlLauncher.shouldThrow = true;
    await tester.tap(find.byTooltip('Workspace options'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Open in browser'));
    await tester.pumpAndSettle();
    expect(find.text('Could not open a browser.'), findsOneWidget);
  });

  testWidgets('Back navigation calls goBack only when WebView has history', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: WorkspaceScreen(endpoint: endpoint, changeServer: () {}),
      ),
    );
    await tester.pump();

    webView.canGoBackValue = true;
    webView.onPageFinished!('https://planner.example.net/#settings');
    await tester.pump();
    await tester.pump();

    final popScope = tester.widget<PopScope<Object?>>(
      find.byType(PopScope<Object?>),
    );
    expect(popScope.canPop, isFalse);
    popScope.onPopInvokedWithResult!(false, null);
    await tester.pump();
    expect(webView.goBackCalls, 1);

    webView.canGoBackValue = false;
    webView.onUrlChange!(
      const UrlChange(url: 'https://planner.example.net/'),
    );
    await tester.pump();
    await tester.pump();
    final updatedPopScope = tester.widget<PopScope<Object?>>(
      find.byType(PopScope<Object?>),
    );
    expect(updatedPopScope.canPop, isTrue);
  });

  testWidgets('DaymarkApp persists endpoint, cancels Change server, and switches origin', (
    tester,
  ) async {
    final saved = <Uri>[];
    await tester.pumpWidget(
      DaymarkApp(
        endpoint: null,
        save: (uri) async => saved.add(uri),
      ),
    );

    await tester.enterText(
      find.byType(TextFormField),
      'https://first.example.net:8443',
    );
    await tester.tap(find.text('Connect'));
    await tester.pump();
    await tester.pump();
    webView.onPageFinished!('https://first.example.net:8443/');
    await tester.pumpAndSettle();

    expect(saved, [Uri.parse('https://first.example.net:8443/')]);
    expect(find.text('first.example.net'), findsOneWidget);

    // Open Change server, confirm Cancel returns without saving.
    await tester.tap(find.byTooltip('Workspace options'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Change server'));
    await tester.pumpAndSettle();
    expect(find.text('Connect to Daymark'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pump();
    await tester.pump();
    webView.onPageFinished!('https://first.example.net:8443/');
    await tester.pumpAndSettle();
    expect(saved.length, 1);
    expect(find.text('first.example.net'), findsOneWidget);

    // Replace server with a new HTTPS origin and confirm persistence callback.
    await tester.tap(find.byTooltip('Workspace options'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Change server'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byType(TextFormField),
      'https://second.example.net',
    );
    await tester.tap(find.text('Connect'));
    await tester.pump();
    await tester.pump();
    webView.onPageFinished!('https://second.example.net/');
    await tester.pumpAndSettle();

    expect(saved, [
      Uri.parse('https://first.example.net:8443/'),
      Uri.parse('https://second.example.net/'),
    ]);
    expect(find.text('second.example.net'), findsOneWidget);
  });

  testWidgets(
    'error overlay hides WebView from semantics/stage and recovery restores it without duplicates',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: WorkspaceScreen(endpoint: endpoint, changeServer: () {}),
        ),
      );
      await tester.pump();

      final webViewFinder = find.byType(WebViewWidget, skipOffstage: false);
      final offstageFinder = find
          .ancestor(
            of: webViewFinder,
            matching: find.byType(Offstage, skipOffstage: false),
          )
          .first;
      final excludeFinder = find
          .ancestor(
            of: webViewFinder,
            matching: find.byType(ExcludeSemantics, skipOffstage: false),
          )
          .first;
      expect(tester.widget<Offstage>(offstageFinder).child, isA<ExcludeSemantics>());

      // Initial healthy state: WebView is visible and included in semantics.
      expect(tester.widget<Offstage>(offstageFinder).offstage, isFalse);
      expect(tester.widget<ExcludeSemantics>(excludeFinder).excluding, isFalse);
      expect(webView.controllerCreations, 1);

      // Main-frame failure: WebView is hidden & excluded while overlay controls stay accessible.
      webView.onWebResourceError!(
        const WebResourceError(
          errorCode: -2,
          description: 'host lookup',
          isForMainFrame: true,
        ),
      );
      await tester.pump();
      expect(tester.widget<Offstage>(offstageFinder).offstage, isTrue);
      expect(tester.widget<ExcludeSemantics>(excludeFinder).excluding, isTrue);
      expect(find.text('Could not reach your Daymark server.'), findsOneWidget);
      expect(find.text('Retry'), findsOneWidget);
      expect(find.text('Change server'), findsOneWidget);

      // Retry preserves the single controller and re-shows WebView when page loads.
      webView.initialUrl = 'chrome-error://chromewebdata/';
      await tester.tap(find.text('Retry'));
      await tester.pump();
      expect(webView.controllerCreations, 1);
      expect(tester.widget<Offstage>(offstageFinder).offstage, isFalse);
      expect(tester.widget<ExcludeSemantics>(excludeFinder).excluding, isFalse);

      // Failing again re-hides WebView; page start + finish restores it with no stale overlay.
      webView.onWebResourceError!(
        const WebResourceError(
          errorCode: -2,
          description: 'host lookup',
          isForMainFrame: true,
        ),
      );
      await tester.pump();
      expect(tester.widget<Offstage>(offstageFinder).offstage, isTrue);
      expect(tester.widget<ExcludeSemantics>(excludeFinder).excluding, isTrue);

      webView.onPageStarted!('https://planner.example.net/');
      webView.onPageFinished!('https://planner.example.net/');
      await tester.pump();
      expect(webView.controllerCreations, 1);
      expect(find.text('Could not reach your Daymark server.'), findsNothing);
      expect(tester.widget<Offstage>(offstageFinder).offstage, isFalse);
      expect(tester.widget<ExcludeSemantics>(excludeFinder).excluding, isFalse);
    },
  );
}

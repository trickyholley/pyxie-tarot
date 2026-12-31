import SwiftUI
import Capacitor

struct CapacitorView: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> MainViewController {
        MainViewController.shared
    }

    func updateUIViewController(_ viewController: MainViewController, context: Context) {}
}

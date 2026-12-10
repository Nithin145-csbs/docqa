import { AuthProvider, useAuth } from "./context/AuthContext";
import AuthPage from "./pages/AuthPage";
import ChatPage from "./pages/ChatPage";

function Routes() {
  const { email, loading } = useAuth();
  if (loading) return <div className="flex h-full items-center justify-center text-sm text-slate-400">Loading...</div>;
  return email ? <ChatPage /> : <AuthPage />;
}

export default function App() {
  return (
    <AuthProvider>
      <Routes />
    </AuthProvider>
  );
}

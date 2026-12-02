import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { apiClient, getStoredToken, setStoredToken, type UserProfile } from "./api-client";

interface AuthContextValue {
  user: UserProfile | null;
  activeWorkspaceId: string | null;
  isLoading: boolean;
  setActiveWorkspaceId: (id: string) => void;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(Boolean(getStoredToken()));

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setIsLoading(false);
      return;
    }
    apiClient
      .me()
      .then((profile) => {
        setUser(profile);
        if (profile.workspaces.length > 0) {
          setActiveWorkspaceId(profile.workspaces[0].workspace_id);
        }
      })
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setIsLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const res = await apiClient.login(email, password);
    setStoredToken(res.access_token);
    setUser(res.user);
    if (res.user.workspaces.length > 0) {
      setActiveWorkspaceId(res.user.workspaces[0].workspace_id);
    }
  };

  const logout = () => {
    setStoredToken(null);
    setUser(null);
    setActiveWorkspaceId(null);
  };

  return (
    <AuthContext.Provider
      value={{ user, activeWorkspaceId, isLoading, setActiveWorkspaceId, login, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}

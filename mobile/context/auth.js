import { createContext, useContext, useState, useEffect } from 'react';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import axios from 'axios';

const AuthContext = createContext({});

export const API_URL = Platform.OS === 'web'
  ? 'http://localhost:12398/api'
  : 'http://10.0.2.2:12398/api';
// For physical device, use your IP: http://192.168.1.x:12398/api


// Helper functions for platform-independent storage
async function getToken() {
  if (Platform.OS === 'web') {
    return localStorage.getItem('token');
  }
  return await SecureStore.getItemAsync('token');
}

async function setToken(token) {
  if (Platform.OS === 'web') {
    localStorage.setItem('token', token);
  } else {
    await SecureStore.setItemAsync('token', token);
  }
}

async function deleteToken() {
  if (Platform.OS === 'web') {
    localStorage.removeItem('token');
  } else {
    await SecureStore.deleteItemAsync('token');
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    // Check for stored token
    async function loadUser() {
      try {
        const token = await getToken();
        if (token) {
          // Verify token or just load user profile
          axios.defaults.headers.common['Authorization'] = `Bearer ${token}`;
          try {
            const resp = await axios.get(`${API_URL}/auth/me`);
            setUser(resp.data);
          } catch (e) {
            console.log("Token invalid or expired", e);
            await deleteToken();
            setUser(null);
          }
        }
      } catch (e) {
        console.error("Failed to load user", e);
      } finally {
        setIsLoading(false);
      }
    }
    loadUser();
  }, []);

  const login = async (username, password) => {
    try {
      const resp = await axios.post(`${API_URL}/auth/login`, { username, password });
      const { access_token, user } = resp.data;

      await setToken(access_token);
      axios.defaults.headers.common['Authorization'] = `Bearer ${access_token}`;
      setUser(user);
      return { success: true };
    } catch (e) {
      return { success: false, error: e.response?.data?.msg || e.message };
    }
  };

  const register = async (username, password) => {
    try {
      await axios.post(`${API_URL}/auth/register`, { username, password });
      return { success: true };
    } catch (e) {
      return { success: false, error: e.response?.data?.msg || e.message };
    }
  };

  const logout = async () => {
    await deleteToken();
    axios.defaults.headers.common['Authorization'] = '';
    setUser(null);
  };

  // Billing & Other actions
  const refreshProfile = async () => {
    if (!user) return;
    try {
      const resp = await axios.get(`${API_URL}/auth/me`);
      setUser(resp.data);
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <AuthContext.Provider value={{ user, isLoading, login, register, logout, refreshProfile }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);

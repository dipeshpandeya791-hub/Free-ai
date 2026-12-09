import { StatusBar } from 'expo-status-bar';
import React from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import RootNavigator from './src/navigation';
import { useSession } from './src/store/session';

export default function App() {
  const init = useSession((s) => s.init);
  React.useEffect(() => { void init(); }, [init]);
  return (
    <SafeAreaProvider>
      <StatusBar style="light" />
      <RootNavigator />
    </SafeAreaProvider>
  );
}

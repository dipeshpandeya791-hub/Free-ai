import { Ionicons } from '@expo/vector-icons';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { DarkTheme, NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import React from 'react';
import CreateScreen from '../screens/CreateScreen';
import EditorScreen from '../screens/EditorScreen';
import GeneratingScreen from '../screens/GeneratingScreen';
import HomeScreen from '../screens/HomeScreen';
import ImageToVideoScreen from '../screens/ImageToVideoScreen';
import ProfileScreen from '../screens/ProfileScreen';
import ProjectsScreen from '../screens/ProjectsScreen';
import ResultScreen from '../screens/ResultScreen';
import SplashScreen from '../screens/SplashScreen';
import { colors } from '../theme';

export type RootStackParams = {
  Splash: undefined;
  Main: undefined;
  Generating: { jobId: string };
  Result: { videoId: string };
  Editor: { videoId: string };
};
export type TabParams = {
  Home: undefined; Create: undefined; Image: undefined; Projects: undefined; Profile: undefined;
};

const Stack = createNativeStackNavigator<RootStackParams>();
const Tab = createBottomTabNavigator<TabParams>();

const ICONS: Record<keyof TabParams, [keyof typeof Ionicons.glyphMap, keyof typeof Ionicons.glyphMap]> = {
  Home: ['home', 'home-outline'],
  Create: ['compass', 'compass-outline'],
  Image: ['image', 'image-outline'],
  Projects: ['albums', 'albums-outline'],
  Profile: ['person', 'person-outline'],
};
const LABELS: Record<keyof TabParams, string> = {
  Home: 'Home', Create: 'Create', Image: 'Image to Video', Projects: 'Projects', Profile: 'Profile',
};

function Tabs() {
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        headerShown: false,
        tabBarActiveTintColor: colors.cyan,
        tabBarInactiveTintColor: colors.textFaint,
        tabBarLabel: LABELS[route.name],
        tabBarLabelStyle: { fontSize: 10, fontWeight: '600' },
        tabBarStyle: { backgroundColor: '#0A1030', borderTopColor: colors.border },
        tabBarIcon: ({ focused, color, size }) => (
          <Ionicons name={ICONS[route.name][focused ? 0 : 1]} size={size} color={color} />
        ),
      })}
    >
      <Tab.Screen name="Home" component={HomeScreen} />
      <Tab.Screen name="Create" component={CreateScreen} />
      <Tab.Screen name="Image" component={ImageToVideoScreen} />
      <Tab.Screen name="Projects" component={ProjectsScreen} />
      <Tab.Screen name="Profile" component={ProfileScreen} />
    </Tab.Navigator>
  );
}

const theme = {
  ...DarkTheme,
  colors: { ...DarkTheme.colors, background: colors.bg, card: colors.bgAlt, primary: colors.cyan, text: colors.text, border: colors.border },
};

export default function RootNavigator() {
  return (
    <NavigationContainer theme={theme}>
      <Stack.Navigator screenOptions={{ headerShown: false, animation: 'fade' }}>
        <Stack.Screen name="Splash" component={SplashScreen} />
        <Stack.Screen name="Main" component={Tabs} />
        <Stack.Screen name="Generating" component={GeneratingScreen} options={{ gestureEnabled: false }} />
        <Stack.Screen name="Result" component={ResultScreen} />
        <Stack.Screen name="Editor" component={EditorScreen} />
      </Stack.Navigator>
    </NavigationContainer>
  );
}

import { Ionicons } from '@expo/vector-icons';
import { LinearGradient } from 'expo-linear-gradient';
import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { GradientButton, Screen } from '../components/ui';
import { colors, font, gradients, space } from '../theme';

const FEATURES = ['Text-to-Video', 'Image-to-Video', 'Up to 60 Seconds', 'No Subscription Required', 'Free and Open Source'];

export default function SplashScreen({ navigation }: any) {
  return (
    <Screen style={{ padding: space.xl, justifyContent: 'center' }}>
      <View style={{ alignItems: 'center', gap: space.lg }}>
        <LinearGradient colors={gradients.accent} style={styles.logo}>
          <Ionicons name="play" size={64} color="#fff" />
        </LinearGradient>
        <Text style={[font.title, { fontSize: 36, textAlign: 'center' }]}>Free AI{'\n'}Video Studio</Text>
        <Text style={[font.body, { textAlign: 'center', color: colors.textDim }]}>
          Create videos from your ideas with open-source models running on ComfyUI.
        </Text>
        <View style={{ alignSelf: 'stretch', gap: space.sm, marginVertical: space.lg }}>
          {FEATURES.map((t) => (
            <View key={t} style={{ flexDirection: 'row', gap: space.sm, alignItems: 'center' }}>
              <Ionicons name="checkmark-circle" size={20} color={colors.success} />
              <Text style={font.body}>{t}</Text>
            </View>
          ))}
        </View>
        <GradientButton title="Get Started" icon="arrow-forward" onPress={() => navigation.replace('Main')} style={{ alignSelf: 'stretch' }} />
        <Text style={[font.small, { textAlign: 'center', color: colors.textFaint }]}>
          Generation uses shared GPU workers. Queues and limits apply, and nothing is ever charged.
        </Text>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  logo: { width: 120, height: 120, borderRadius: 32, alignItems: 'center', justifyContent: 'center' },
});

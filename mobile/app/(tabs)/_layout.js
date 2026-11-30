import { Tabs } from 'expo-router';
// import { Ionicons } from '@expo/vector-icons'; // Assuming expo vector icons available

export default function TabLayout() {
    return (
        <Tabs screenOptions={{
            tabBarActiveTintColor: '#ff2442',
            headerShown: true
        }}>
            <Tabs.Screen
                name="home"
                options={{
                    title: 'Generate',
                    // tabBarIcon: ({ color }) => <Ionicons name="create-outline" size={24} color={color} />
                }}
            />
            <Tabs.Screen
                name="profile"
                options={{
                    title: 'Profile',
                    // tabBarIcon: ({ color }) => <Ionicons name="person-outline" size={24} color={color} />
                }}
            />
        </Tabs>
    );
}

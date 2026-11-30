import { useState, useEffect } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, Alert, ScrollView } from 'react-native';
import { useAuth, API_URL } from '../../context/auth';
import axios from 'axios';

export default function Profile() {
    const { user, logout, refreshProfile } = useAuth();
    const [giftCode, setGiftCode] = useState('');
    const [isRedeeming, setIsRedeeming] = useState(false);
    const [transactions, setTransactions] = useState([]);

    const [textKey, setTextKey] = useState('');
    const [imageKey, setImageKey] = useState('');

    useEffect(() => {
        refreshProfile();
        fetchTransactions();
    }, []);

    useEffect(() => {
        if (user) {
            setTextKey(user.custom_api_key_text || '');
            setImageKey(user.custom_api_key_image || '');
        }
    }, [user]);

    const fetchTransactions = async () => {
        try {
            const resp = await axios.get(`${API_URL}/billing/transactions`);
            setTransactions(resp.data);
        } catch (e) {
            console.log('Failed to fetch transactions', e);
        }
    };

    const handleUpdateKeys = async () => {
        try {
            await axios.put(`${API_URL}/auth/me`, {
                custom_api_key_text: textKey,
                custom_api_key_image: imageKey
            });
            Alert.alert("Success", "Keys updated");
            refreshProfile();
        } catch (e) {
            Alert.alert("Error", "Failed to update keys");
        }
    };

    const handleRedeem = async () => {
        if (!giftCode) return;
        setIsRedeeming(true);
        try {
            const resp = await axios.post(`${API_URL}/billing/cards/redeem`, { code: giftCode });
            Alert.alert('Success', resp.data.msg);
            setGiftCode('');
            refreshProfile();
            fetchTransactions();
        } catch (e) {
            Alert.alert('Error', e.response?.data?.msg || 'Redemption failed');
        } finally {
            setIsRedeeming(false);
        }
    };

    if (!user) return <View><Text>Loading...</Text></View>;

    return (
        <ScrollView style={styles.container}>
            <View style={styles.header}>
                <Text style={styles.username}>@{user.username}</Text>
                <Text style={styles.balance}>Balance: ¥{user.balance?.toFixed(2)}</Text>
                {user.subscription_end && (
                    <Text style={styles.sub}>Subscription until: {user.subscription_end}</Text>
                )}
            </View>

            <View style={styles.section}>
                <Text style={styles.sectionTitle}>Custom API Keys (Optional)</Text>
                <Text style={styles.label}>Text Generation Key (Gemini/OpenAI)</Text>
                <TextInput
                    style={styles.input}
                    value={textKey}
                    onChangeText={setTextKey}
                    placeholder="Platform key used if empty"
                    secureTextEntry
                />
                <Text style={styles.label}>Image Generation Key</Text>
                <TextInput
                    style={styles.input}
                    value={imageKey}
                    onChangeText={setImageKey}
                    placeholder="Platform key used if empty"
                    secureTextEntry
                />
                <TouchableOpacity style={[styles.button, styles.secondary]} onPress={handleUpdateKeys} accessibilityRole="button">
                    <Text style={styles.secondaryText}>Save Keys</Text>
                </TouchableOpacity>
            </View>

            <View style={styles.section}>
                <Text style={styles.sectionTitle}>Recharge / Gift Code</Text>
                <TextInput
                    style={styles.input}
                    placeholder="Enter Gift Code"
                    value={giftCode}
                    onChangeText={setGiftCode}
                    autoCapitalize="characters"
                />
                <TouchableOpacity style={styles.button} onPress={handleRedeem} disabled={isRedeeming} accessibilityRole="button">
                    <Text style={styles.buttonText}>{isRedeeming ? 'Redeeming...' : 'Redeem'}</Text>
                </TouchableOpacity>
            </View>

            <View style={styles.section}>
                <Text style={styles.sectionTitle}>Recent Transactions</Text>
                {transactions.map(t => (
                    <View key={t.id} style={styles.txnItem}>
                        <Text style={styles.txnDesc}>{t.description}</Text>
                        <Text style={[styles.txnAmount, t.amount > 0 ? styles.positive : styles.negative]}>
                            {t.amount > 0 ? '+' : ''}{t.amount}
                        </Text>
                    </View>
                ))}
            </View>

            <TouchableOpacity style={[styles.button, styles.logout]} onPress={logout}>
                <Text style={styles.buttonText}>Logout</Text>
            </TouchableOpacity>
        </ScrollView>
    );
}

const styles = StyleSheet.create({
    container: { flex: 1, backgroundColor: '#f5f5f5', padding: 20 },
    header: { alignItems: 'center', marginBottom: 30, padding: 20, backgroundColor: '#fff', borderRadius: 15 },
    username: { fontSize: 20, fontWeight: 'bold', marginBottom: 5 },
    balance: { fontSize: 24, color: '#ff2442', fontWeight: 'bold' },
    sub: { fontSize: 14, color: '#666', marginTop: 5 },
    section: { backgroundColor: '#fff', padding: 20, borderRadius: 15, marginBottom: 20 },
    sectionTitle: { fontSize: 18, fontWeight: 'bold', marginBottom: 15 },
    input: { borderWidth: 1, borderColor: '#eee', padding: 12, borderRadius: 8, marginBottom: 10, fontSize: 16 },
    button: { backgroundColor: '#ff2442', padding: 15, borderRadius: 10, alignItems: 'center' },
    buttonText: { color: '#fff', fontWeight: 'bold', fontSize: 16 },
    label: { fontSize: 14, color: '#666', marginBottom: 5 },
    secondary: { backgroundColor: '#f0f0f0', marginTop: 5 },
    secondaryText: { color: '#333', fontWeight: 'bold', fontSize: 16 },
    logout: { backgroundColor: '#333', marginTop: 10, marginBottom: 40 },
    txnItem: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: '#eee' },
    txnDesc: { flex: 1, fontSize: 14, color: '#333' },
    txnAmount: { fontSize: 14, fontWeight: 'bold' },
    positive: { color: 'green' },
    negative: { color: 'red' }
});

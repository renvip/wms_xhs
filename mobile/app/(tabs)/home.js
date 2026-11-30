import { useState } from 'react';
import { View, Text, TextInput, TouchableOpacity, StyleSheet, ScrollView, Alert, Image, ActivityIndicator } from 'react-native';
import { useAuth, API_URL } from '../../context/auth';
import axios from 'axios';

export default function Home() {
    const { user } = useAuth();
    const [topic, setTopic] = useState('');
    const [step, setStep] = useState('input'); // input, generating_outline, outline_review, generating_images, result
    const [outline, setOutline] = useState('');
    const [pages, setPages] = useState([]);
    const [taskId, setTaskId] = useState('');
    const [generatedImages, setGeneratedImages] = useState([]);
    const [progressMsg, setProgressMsg] = useState('');

    const handleGenerateOutline = async () => {
        if (!topic) return Alert.alert("Topic required");
        setStep('generating_outline');
        try {
            const resp = await axios.post(`${API_URL}/outline/outline`, { topic });
            setOutline(resp.data.outline);
            setPages(resp.data.pages);
            setStep('outline_review');
        } catch (e) {
            Alert.alert("Error", e.response?.data?.error || "Failed to generate outline");
            setStep('input');
        }
    };

    const handleGenerateImages = async () => {
        setStep('generating_images');
        setProgressMsg("Starting generation...");
        // Since we can't easily do SSE in RN without extra lib, we'll start task and poll or just wait.
        // However, our backend /generate returns a STREAM. 
        // Standard axios might buffer it or fail to parse JSON if we expect JSON.
        // We can try to use standard `fetch`.

        try {
            const newTaskId = `task_${Date.now()}`;
            setTaskId(newTaskId);

            // We use fetch to read the stream?
            // Actually, for simplicity on RN MVP, we might treat it as a long request that returns when done if we don't read stream?
            // But backend yields.
            // Let's use a simpler approach: Just make the request and if it returns 200, we assume it's streaming.
            // We can't really parse the stream easily here without a parser.
            // Workaround: We just fire the request. The backend will deduct money and start generating.
            // But wait, the backend generates INSIDE the generator function. If client disconnects/doesn't read, does it stop?
            // Flask `Response(generate())`.
            // If we just await `axios.post`, it might wait until END of stream? If so, we get a huge string of "data: ...\n\n".
            // We can split it.

            const resp = await axios.post(`${API_URL}/image/generate`, {
                pages,
                task_id: newTaskId,
                full_outline: outline,
                user_topic: topic
            }, {
                responseType: 'text' // Get raw text
            });

            // Parse the SSE stream manually
            const lines = resp.data.split('\n');
            const images = [];
            lines.forEach(line => {
                if (line.startsWith('data: ')) {
                    try {
                        const jsonStr = line.replace('data: ', '');
                        const data = JSON.parse(jsonStr);
                        if (data.status === 'done' && data.image_url) {
                            images.push(data.image_url);
                        }
                    } catch (e) { }
                }
            });

            setGeneratedImages(images);
            setStep('result');

        } catch (e) {
            // If 402, show logic
            if (e.response?.status === 402) {
                Alert.alert("Payment Required", e.response.data.error);
            } else {
                Alert.alert("Error", "Generation failed. Check logs.");
            }
            setStep('outline_review');
        }
    };

    return (
        <ScrollView style={styles.container}>
            {step === 'input' && (
                <View style={styles.section}>
                    <Text style={styles.title}>What do you want to create?</Text>
                    <TextInput
                        style={[styles.input, { height: 100 }]}
                        placeholder="E.g. A guide to making coffee"
                        multiline
                        value={topic}
                        onChangeText={setTopic}
                    />
                    <TouchableOpacity style={styles.button} onPress={handleGenerateOutline}>
                        <Text style={styles.buttonText}>Generate Outline</Text>
                    </TouchableOpacity>
                </View>
            )}

            {step === 'generating_outline' && (
                <View style={styles.center}>
                    <ActivityIndicator size="large" color="#ff2442" />
                    <Text style={styles.loadingText}>Generating Outline...</Text>
                </View>
            )}

            {step === 'outline_review' && (
                <View style={styles.section}>
                    <Text style={styles.title}>Review Outline {pages.length > 0 && `(${pages.length} Pages)`}</Text>
                    <View style={styles.outlineBox}>
                        <Text style={styles.outlineText}>{outline}</Text>
                    </View>
                    <Text style={styles.costInfo}>Estimated Cost: ¥{(pages.length * 0.4).toFixed(2)}</Text>

                    <View style={styles.row}>
                        <TouchableOpacity style={[styles.button, styles.secondary]} onPress={() => setStep('input')}>
                            <Text style={styles.secondaryText}>Back</Text>
                        </TouchableOpacity>
                        <TouchableOpacity style={[styles.button, { flex: 1 }]} onPress={handleGenerateImages}>
                            <Text style={styles.buttonText}>Generate Images</Text>
                        </TouchableOpacity>
                    </View>
                </View>
            )}

            {step === 'generating_images' && (
                <View style={styles.center}>
                    <ActivityIndicator size="large" color="#ff2442" />
                    <Text style={styles.loadingText}>{progressMsg || "Generating Images..."}</Text>
                    <Text style={styles.subText}>This may take a minute. Please wait.</Text>
                </View>
            )}

            {step === 'result' && (
                <View style={styles.section}>
                    <Text style={styles.title}>Result</Text>
                    <View style={styles.grid}>
                        {generatedImages.map((url, idx) => (
                            <Image
                                key={idx}
                                source={{ uri: `${API_URL}${url}` }}
                                style={styles.resultImage}
                            />
                        ))}
                    </View>
                    <TouchableOpacity style={styles.button} onPress={() => setStep('input')}>
                        <Text style={styles.buttonText}>Start New</Text>
                    </TouchableOpacity>
                </View>
            )}

        </ScrollView>
    );
}

const styles = StyleSheet.create({
    container: { flex: 1, backgroundColor: '#f9f9f9' },
    section: { padding: 20 },
    title: { fontSize: 24, fontWeight: 'bold', marginBottom: 20, color: '#333' },
    input: { backgroundColor: '#fff', padding: 15, borderRadius: 10, fontSize: 16, textAlignVertical: 'top' },
    button: { backgroundColor: '#ff2442', padding: 15, borderRadius: 10, alignItems: 'center', marginTop: 20 },
    buttonText: { color: '#fff', fontSize: 18, fontWeight: 'bold' },
    center: { flex: 1, justifyContent: 'center', alignItems: 'center', marginTop: 100 },
    loadingText: { marginTop: 20, fontSize: 18, color: '#666' },
    subText: { marginTop: 10, color: '#999' },
    outlineBox: { backgroundColor: '#fff', padding: 15, borderRadius: 10, maxHeight: 300 },
    outlineText: { fontSize: 15, lineHeight: 22, color: '#444' },
    costInfo: { marginTop: 15, fontSize: 16, color: '#ff2442', fontWeight: 'bold', textAlign: 'right' },
    row: { flexDirection: 'row', gap: 10 },
    secondary: { backgroundColor: '#ddd', flex: 0.4 },
    secondaryText: { color: '#333', fontSize: 18, fontWeight: 'bold' },
    grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
    resultImage: { width: '48%', aspectRatio: 3 / 4, borderRadius: 8, backgroundColor: '#eee' }
});

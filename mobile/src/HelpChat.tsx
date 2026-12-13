// In-app help assistant. Answers come from the backend (the AI key never leaves the server).
import { ComponentRef, useRef, useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, Modal, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { ChatMsg, helpChat } from './api';

const SUGGESTIONS = [
  'How do I record for robot mode?',
  'Why is my score low?',
  'How do rewards work?',
  'Is my video shown publicly?',
  'Why is my clip not on the map?',
];

const HELLO: ChatMsg = {
  role: 'assistant',
  content: 'Hi! I can help with recording good clips, scores, the map, privacy and rewards. What would you like to know?',
};

export default function HelpChat({ visible, close }: { visible: boolean; close: () => void }) {
  const [msgs, setMsgs] = useState<ChatMsg[]>([HELLO]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);

  const send = async (q: string) => {
    const question = q.trim();
    if (!question || busy) return;
    const next: ChatMsg[] = [...msgs, { role: 'user', content: question }];
    setMsgs(next);
    setText('');
    setBusy(true);
    try {
      const reply = await helpChat(next.filter(m => m !== HELLO));
      setMsgs([...next, { role: 'assistant', content: reply }]);
    } catch (e: any) {
      setMsgs([...next, { role: 'assistant', content: `Sorry, I couldn’t answer just now: ${e.message}` }]);
    } finally {
      setBusy(false);
      setTimeout(() => scroll.current?.scrollToEnd({ animated: true }), 50);
    }
  };

  return (
    <Modal visible={visible} animationType="slide" supportedOrientations={['landscape', 'portrait']} onRequestClose={close}>
      <KeyboardAvoidingView style={st.fill} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <View style={st.head}>
          <Text style={st.title}>Help</Text>
          <Pressable onPress={close} style={st.close}><Text style={st.closeText}>Done</Text></Pressable>
        </View>
        <ScrollView ref={scroll} style={st.fill} contentContainerStyle={st.list}
          onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: true })}>
          {msgs.map((m, i) => (
            <View key={i} style={[st.bubble, m.role === 'user' ? st.me : st.bot]}>
              <Text style={[st.bubbleText, m.role === 'user' && { color: '#000' }]}>{m.content}</Text>
            </View>
          ))}
          {busy && <View style={[st.bubble, st.bot]}><ActivityIndicator color="#fff" /></View>}
          {msgs.length === 1 && (
            <View style={st.chips}>
              {SUGGESTIONS.map(s => (
                <Pressable key={s} style={st.chip} onPress={() => send(s)}><Text style={st.chipText}>{s}</Text></Pressable>
              ))}
            </View>
          )}
        </ScrollView>
        <View style={st.inputRow}>
          <TextInput value={text} onChangeText={setText} placeholder="Ask a question" placeholderTextColor="#8e8e93"
            style={st.input} onSubmitEditing={() => send(text)} returnKeyType="send" maxLength={500} />
          <Pressable style={[st.send, (!text.trim() || busy) && { opacity: 0.4 }]} onPress={() => send(text)} disabled={!text.trim() || busy}>
            <Text style={st.sendText}>Send</Text>
          </Pressable>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const st = StyleSheet.create({
  fill: { flex: 1, backgroundColor: '#000' },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 24, paddingTop: 14, paddingBottom: 8 },
  title: { color: '#fff', fontSize: 22, fontWeight: '800' },
  close: { paddingVertical: 6, paddingHorizontal: 8 },
  closeText: { color: '#7cc4ff', fontSize: 17, fontWeight: '600' },
  list: { paddingHorizontal: 24, paddingBottom: 16, gap: 8 },
  bubble: { maxWidth: '78%', borderRadius: 16, paddingVertical: 10, paddingHorizontal: 14 },
  bot: { alignSelf: 'flex-start', backgroundColor: '#2c2c2e' },
  me: { alignSelf: 'flex-end', backgroundColor: '#fff' },
  bubbleText: { color: '#fff', fontSize: 15, lineHeight: 21 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 6 },
  chip: { borderColor: '#48484a', borderWidth: 1, borderRadius: 999, paddingVertical: 7, paddingHorizontal: 12 },
  chipText: { color: '#e5e5ea', fontSize: 14 },
  inputRow: { flexDirection: 'row', gap: 10, paddingHorizontal: 24, paddingVertical: 10, borderTopColor: '#2c2c2e', borderTopWidth: 1 },
  input: { flex: 1, backgroundColor: '#1c1c1e', color: '#fff', borderRadius: 999, paddingHorizontal: 16, paddingVertical: 10, fontSize: 16 },
  send: { backgroundColor: '#fff', borderRadius: 999, paddingHorizontal: 18, justifyContent: 'center' },
  sendText: { color: '#000', fontSize: 16, fontWeight: '700' },
});

/**
 * Bedrock AI WebSocket Chat Application
 * 
 * 기능:
 * - Amazon Bedrock을 통한 실시간 AI 채팅
 * - DynamoDB 기반 세션 및 메시지 저장
 * - WebSocket을 통한 실시간 스트리밍 응답
 * - 세션 관리 및 대화 히스토리 유지
 */

class ChatApp {
    constructor() {
        // WebSocket 연결 관련
        this.socket = null;
        this.websocketUrl = '';
        
        // 사용자 및 세션 정보
        this.username = 'User';
        this.selectedSessionId = null;
        
        // AI 스트리밍 메시지 관련
        this.currentAIMessage = null;
        this.currentAIText = '';
        
        this.initializeApp();
    }

    /**
     * 애플리케이션 초기화
     */
    initializeApp() {
        this.initElements();
        this.bindEvents();
    }

    /**
     * DOM 요소 초기화
     */
    initElements() {
        // 상태 및 메시지 영역
        this.statusEl = document.getElementById('status');
        this.messagesEl = document.getElementById('messages');
        
        // 입력 요소들
        this.messageInput = document.getElementById('messageInput');
        this.sendButton = document.getElementById('sendButton');
        this.usernameInput = document.getElementById('usernameInput');
        this.websocketUrlInput = document.getElementById('websocketUrl');
        this.connectButton = document.getElementById('connectButton');
        
        // 세션 관리 영역
        this.sidebar = document.getElementById('sidebar');
        this.sessionList = document.getElementById('sessionList');
        this.newSessionButton = document.getElementById('newSessionButton');
    }

    /**
     * 이벤트 리스너 바인딩
     */
    bindEvents() {
        this.connectButton.addEventListener('click', () => this.handleConnect());
        this.sendButton.addEventListener('click', () => this.sendMessage());
        this.messageInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') this.sendMessage();
        });
        this.usernameInput.addEventListener('change', (e) => {
            this.username = e.target.value || 'User';
        });
        this.newSessionButton.addEventListener('click', () => this.createNewSession());
    }

    // ==================== WebSocket 연결 관리 ====================

    /**
     * 연결 버튼 클릭 처리
     */
    handleConnect() {
        this.websocketUrl = this.websocketUrlInput.value.trim();
        if (!this.websocketUrl) {
            alert('WebSocket URL을 입력하세요');
            return;
        }
        this.loadSessions();
    }

    /**
     * WebSocket 연결 설정
     */
    connect() {
        // 기존 연결이 있다면 정리
        if (this.socket) {
            console.log('기존 연결 정리 중...');
            this.cleanupConnection();
        }
        
        this.updateStatus('연결 중...', 'connecting');
        
        try {
            const wsUrl = this.buildWebSocketUrl();
            console.log('연결 시도:', wsUrl);
            
            this.socket = new WebSocket(wsUrl);
            this.setupWebSocketHandlers();
            
        } catch (error) {
            console.error('연결 실패:', error);
            this.updateStatus('연결 실패', 'disconnected');
        }
    }

    /**
     * WebSocket URL 구성
     */
    buildWebSocketUrl() {
        let wsUrl = `${this.websocketUrl}?name=${encodeURIComponent(this.username)}`;
        if (this.selectedSessionId) {
            wsUrl += `&session_id=${this.selectedSessionId}`;
        }
        return wsUrl;
    }

    /**
     * WebSocket 이벤트 핸들러 설정
     */
    setupWebSocketHandlers() {
        this.socket.onopen = () => this.handleWebSocketOpen();
        this.socket.onmessage = (event) => this.handleWebSocketMessage(event);
        this.socket.onclose = (event) => this.handleWebSocketClose(event);
        this.socket.onerror = (error) => this.handleWebSocketError(error);
    }

    /**
     * WebSocket 연결 성공 처리
     */
    handleWebSocketOpen() {
        this.updateStatus('연결됨', 'connected');
        this.messageInput.disabled = false;
        this.sendButton.disabled = false;
        this.connectButton.textContent = '연결 해제';
        
        const sessionInfo = this.selectedSessionId ? 
            `세션: ${this.selectedSessionId.substring(8, 16)}` : '새 세션';
        this.addMessage('시스템', `AI와 1:1 채팅에 연결되었습니다. (${sessionInfo})`, 'system', false);
        
        // 세션 목록 자동 요청
        this.requestSessions();
    }

    /**
     * WebSocket 메시지 수신 처리
     */
    handleWebSocketMessage(event) {
        try {
            const data = JSON.parse(event.data);
            this.processWebSocketMessage(data);
        } catch (e) {
            // 이전 버전 호환성 처리
            this.handleLegacyMessage(event.data);
        }
    }

    /**
     * WebSocket 메시지 타입별 처리
     */
    processWebSocketMessage(data) {
        const messageHandlers = {
            'status': () => this.showTypingIndicator(data.message),
            'stream_start': () => this.handleStreamStart(),
            'chunk': () => this.appendToCurrentAIMessage(data.text),
            'stream_end': () => this.finishAIMessage(),
            'error': () => this.handleError(data.message),
            'sessions': () => this.handleSessionsReceived(data.sessions),
            'messages': () => this.handleMessagesReceived(data.messages)
        };

        const handler = messageHandlers[data.type];
        if (handler) {
            handler();
        }
    }

    /**
     * WebSocket 연결 종료 처리
     */
    handleWebSocketClose(event) {
        console.log('WebSocket 연결 종료:', event.code, event.reason);
        
        // 정상 종료(1000) 또는 의도적 종료가 아닌 경우만 UI 업데이트
        if (event.code !== 1000 && this.socket) {
            this.updateStatus('연결 해제됨', 'disconnected');
            this.messageInput.disabled = true;
            this.sendButton.disabled = true;
            this.connectButton.textContent = '세션 로드';
        }
        
        // 소켓 참조 제거
        if (this.socket && this.socket.readyState === WebSocket.CLOSED) {
            this.socket = null;
        }
    }

    /**
     * WebSocket 오류 처리
     */
    handleWebSocketError(error) {
        console.error('WebSocket 오류:', error);
        this.updateStatus('연결 오류', 'disconnected');
        this.addMessage('시스템', '연결 오류가 발생했습니다.', 'system');
    }

    /**
     * WebSocket 연결 해제
     */
    disconnect() {
        this.cleanupConnection();
    }
    
    /**
     * 연결 완전 정리
     */
    cleanupConnection() {
        if (this.socket) {
            // 이벤트 핸들러 제거
            this.socket.onopen = null;
            this.socket.onmessage = null;
            this.socket.onclose = null;
            this.socket.onerror = null;
            
            // 연결 종료
            if (this.socket.readyState === WebSocket.OPEN || 
                this.socket.readyState === WebSocket.CONNECTING) {
                this.socket.close();
            }
            
            this.socket = null;
        }
        
        // UI 상태 초기화
        this.updateStatus('연결 해제됨', 'disconnected');
        this.messageInput.disabled = true;
        this.sendButton.disabled = true;
        this.connectButton.textContent = '세션 로드';
        
        // 스트리밍 상태 초기화
        this.currentAIMessage = null;
        this.currentAIText = '';
        this.hideTypingIndicator();
    }

    // ==================== 메시지 처리 ====================

    /**
     * 메시지 전송
     */
    sendMessage() {
        const message = this.messageInput.value.trim();
        if (!message || !this.socket) return;

        const payload = {
            action: 'sendmessage',
            msg: message
        };

        this.socket.send(JSON.stringify(payload));
        this.addMessage(this.username, message, 'user');
        this.messageInput.value = '';
    }

    /**
     * 일반 메시지 추가
     */
    addMessage(sender, message, type, saveToStorage = true) {
        const messageEl = this.createMessageElement(message, type);
        this.appendMessageToChat(messageEl);
        
        if (saveToStorage && this.selectedSessionId && type !== 'system') {
            this.saveMessageToSession(sender, message, type);
        }
    }

    /**
     * 마크다운 메시지 추가 (AI 응답용)
     */
    addMarkdownMessage(sender, message, type, saveToStorage = true) {
        const messageEl = document.createElement('div');
        messageEl.className = `message ${type}`;
        messageEl.innerHTML = marked.parse(message);
        this.appendMessageToChat(messageEl);
        
        if (saveToStorage && this.selectedSessionId && type !== 'system') {
            this.saveMessageToSession(sender, message, type);
        }
    }

    /**
     * 메시지 요소 생성
     */
    createMessageElement(message, type) {
        const messageEl = document.createElement('div');
        messageEl.className = `message ${type}`;
        
        if (type === 'system') {
            messageEl.textContent = message;
            messageEl.style.textAlign = 'center';
            messageEl.style.fontStyle = 'italic';
            messageEl.style.color = '#666';
        } else {
            messageEl.textContent = message;
        }
        
        return messageEl;
    }

    /**
     * 메시지를 채팅창에 추가
     */
    appendMessageToChat(messageEl) {
        this.messagesEl.appendChild(messageEl);
        this.messagesEl.scrollTop = this.messagesEl.scrollHeight;
    }

    // ==================== AI 스트리밍 처리 ====================

    /**
     * 스트리밍 시작 처리
     */
    handleStreamStart() {
        this.hideTypingIndicator();
        this.startNewAIMessage();
    }

    /**
     * 새 AI 메시지 시작
     */
    startNewAIMessage() {
        this.currentAIMessage = document.createElement('div');
        this.currentAIMessage.className = 'message ai';
        this.currentAIMessage.innerHTML = '';
        this.currentAIText = '';
        this.appendMessageToChat(this.currentAIMessage);
    }

    /**
     * AI 메시지에 텍스트 추가 (실시간 스트리밍)
     */
    appendToCurrentAIMessage(text) {
        if (this.currentAIMessage) {
            this.currentAIText += text;
            this.currentAIMessage.innerHTML = marked.parse(this.currentAIText);
            this.messagesEl.scrollTop = this.messagesEl.scrollHeight;
        }
    }

    /**
     * AI 메시지 완료 처리
     */
    finishAIMessage() {
        if (this.currentAIMessage && this.currentAIText) {
            this.currentAIMessage.innerHTML = marked.parse(this.currentAIText);
            
            if (this.selectedSessionId) {
                this.saveMessageToSession('AI', this.currentAIText, 'ai');
            }
        }
        this.currentAIMessage = null;
        this.currentAIText = '';
    }

    /**
     * 타이핑 인디케이터 표시
     */
    showTypingIndicator(message) {
        this.hideTypingIndicator();
        const indicator = document.createElement('div');
        indicator.className = 'message ai typing-indicator';
        indicator.textContent = message;
        indicator.id = 'typing-indicator';
        this.appendMessageToChat(indicator);
    }

    /**
     * 타이핑 인디케이터 숨김
     */
    hideTypingIndicator() {
        const indicator = document.getElementById('typing-indicator');
        if (indicator) {
            indicator.remove();
        }
    }

    // ==================== 세션 관리 ====================

    /**
     * 세션 목록 로드
     */
    loadSessions() {
        if (!this.username || !this.websocketUrl) {
            alert('사용자명과 WebSocket URL을 입력하세요');
            return;
        }
        
        this.loadSessionsFromDynamoDB();
        this.sidebar.style.display = 'block';
    }

    /**
     * DynamoDB에서 세션 목록 로드
     */
    loadSessionsFromDynamoDB() {
        console.log('세션 로드 시작:', this.websocketUrl, this.username);
        
        const tempSocket = new WebSocket(`${this.websocketUrl}?name=${encodeURIComponent(this.username)}`);
        const timeout = setTimeout(() => {
            console.log('세션 로드 타임아웃');
            tempSocket.close();
            this.displaySessions([]);
        }, 5000);
        
        tempSocket.onopen = () => {
            console.log('임시 소켓 연결 성공');
            const message = JSON.stringify({ action: 'sendmessage', msg: '', internal_action: 'getsessions' });
            tempSocket.send(message);
        };
        
        tempSocket.onmessage = (event) => {
            clearTimeout(timeout);
            try {
                const data = JSON.parse(event.data);
                if (data.type === 'sessions') {
                    const sessions = data.sessions || [];
                    sessions.sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at));
                    this.displaySessions(sessions);
                } else if (data.type === 'error') {
                    console.error('서버 오류:', data.message);
                    this.displaySessions([]);
                }
            } catch (e) {
                console.error('세션 데이터 파싱 실패:', e);
                this.displaySessions([]);
            }
            tempSocket.close();
        };
        
        tempSocket.onerror = (error) => {
            console.error('세션 로드 WebSocket 오류:', error);
            clearTimeout(timeout);
            this.displaySessions([]);
            tempSocket.close();
        };
        
        tempSocket.onclose = (event) => {
            console.log('임시 소켓 연결 종료:', event.code, event.reason);
            clearTimeout(timeout);
        };
    }

    /**
     * 세션 목록 표시
     */
    displaySessions(sessions) {
        this.sessionList.innerHTML = '';
        
        sessions.forEach(session => {
            const sessionItem = this.createSessionItem(session);
            this.sessionList.appendChild(sessionItem);
        });
    }

    /**
     * 세션 아이템 생성
     */
    createSessionItem(session) {
        const sessionItem = document.createElement('div');
        sessionItem.className = 'session-item';
        
        const title = session.title || `세션 ${session.session_id.substring(8, 16)}`;
        const date = this.formatSessionDate(session.updated_at);
        
        sessionItem.innerHTML = `
            <div class="session-title">${title}</div>
            <div class="session-date">${date}</div>
        `;
        
        sessionItem.addEventListener('click', () => this.selectSession(session, sessionItem));
        
        return sessionItem;
    }

    /**
     * 세션 날짜 포맷팅 (UTC → KST 변환)
     */
    formatSessionDate(utcDateString) {
        const utcDate = new Date(utcDateString);
        const kstDate = new Date(utcDate.getTime() + (9 * 60 * 60 * 1000));
        return kstDate.toLocaleString('ko-KR', {
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        });
    }

    /**
     * 세션 선택 처리
     */
    selectSession(session, sessionItem) {
        // 기존 선택 해제
        document.querySelectorAll('.session-item').forEach(item => 
            item.classList.remove('selected')
        );
        sessionItem.classList.add('selected');
        
        this.selectedSessionId = session.session_id;
        
        // 기존 연결 완전 정리
        this.cleanupConnection();
        
        // 채팅창 초기화
        this.messagesEl.innerHTML = '';
        
        // 세션 메시지 로드 후 새 연결
        this.loadSessionMessages(session.session_id);
        
        // 연결 상태 초기화 후 새 연결
        setTimeout(() => {
            this.connect();
        }, 100);
    }

    /**
     * 새 세션 생성
     */
    createNewSession() {
        // 기존 연결 완전 정리
        this.cleanupConnection();
        
        // 새 세션 ID 생성
        this.selectedSessionId = 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
        
        // 선택 상태 초기화
        document.querySelectorAll('.session-item').forEach(item => 
            item.classList.remove('selected')
        );
        
        // 채팅창 초기화
        this.messagesEl.innerHTML = '';
        
        // 세션 목록 새로고침 후 새 연결
        this.loadSessions();
        
        // 연결 상태 초기화 후 새 연결
        setTimeout(() => {
            this.connect();
        }, 100);
    }

    // ==================== 메시지 히스토리 관리 ====================

    /**
     * 세션 메시지 로드
     */
    loadSessionMessages(sessionId) {
        const localCount = this.loadLocalMessages(sessionId);
        this.loadMessagesFromDynamoDB(sessionId);
        return localCount;
    }

    /**
     * DynamoDB에서 메시지 로드
     */
    loadMessagesFromDynamoDB(sessionId) {
        console.log('메시지 로드 시작:', sessionId);
        
        const tempSocket = new WebSocket(`${this.websocketUrl}?name=${encodeURIComponent(this.username)}`);
        const timeout = setTimeout(() => {
            console.log('메시지 로드 타임아웃');
            tempSocket.close();
        }, 5000);
        
        tempSocket.onopen = () => {
            console.log('메시지 로드 소켓 연결 성공');
            const message = JSON.stringify({ 
                action: 'sendmessage', 
                msg: '', 
                internal_action: 'getmessages', 
                session_id: sessionId 
            });
            tempSocket.send(message);
        };
        
        tempSocket.onmessage = (event) => {
            console.log('메시지 수신:', event.data);
            clearTimeout(timeout);
            
            try {
                const data = JSON.parse(event.data);
                if (data.type === 'messages') {
                    const dynamoMessages = data.messages || [];
                    if (dynamoMessages.length > 0) {
                        this.messagesEl.innerHTML = '';
                        this.displayMessages(dynamoMessages);
                        setTimeout(() => {
                            this.addMessage('시스템', `DynamoDB에서 ${dynamoMessages.length}개 메시지를 불러왔습니다.`, 'system', false);
                        }, 500);
                    }
                }
            } catch (e) {
                console.error('메시지 데이터 파싱 실패:', e);
            }
            tempSocket.close();
        };
        
        tempSocket.onerror = (error) => {
            console.error('메시지 로드 WebSocket 오류:', error);
            clearTimeout(timeout);
            tempSocket.close();
        };
        
        tempSocket.onclose = (event) => {
            console.log('메시지 로드 소켓 연결 종료:', event.code);
            clearTimeout(timeout);
        };
    }

    /**
     * 로컬 스토리지에서 메시지 로드 (폴백용)
     */
    loadLocalMessages(sessionId) {
        const storageKey = `session_messages_${this.username}_${sessionId}`;
        
        try {
            const savedMessages = localStorage.getItem(storageKey);
            if (savedMessages) {
                const messages = JSON.parse(savedMessages);
                this.displayMessages(messages);
                return messages.length;
            }
        } catch (e) {
            console.error('로컬 메시지 로드 실패:', e);
        }
        
        return 0;
    }

    /**
     * 메시지 목록 표시
     */
    displayMessages(messages) {
        messages.forEach(msg => {
            const sender = msg.sender || 'User';
            const message = msg.message || '';
            const type = sender.toLowerCase() === 'ai' ? 'ai' : 
                        (sender.toLowerCase() === 'user' ? 'user' : 'system');
            
            if (type === 'ai') {
                this.addMarkdownMessage(sender, message, type, false);
            } else {
                this.addMessage(sender, message, type, false);
            }
        });
    }

    // ==================== 로컬 스토리지 관리 ====================

    /**
     * 세션에 메시지 저장 (로컬 스토리지)
     */
    saveMessageToSession(sender, message, type) {
        const storageKey = `session_messages_${this.username}_${this.selectedSessionId}`;
        let messages = [];
        
        try {
            const savedMessages = localStorage.getItem(storageKey);
            if (savedMessages) {
                messages = JSON.parse(savedMessages);
            }
        } catch (e) {
            console.error('메시지 데이터 로드 실패:', e);
        }
        
        messages.push({
            sender: sender,
            message: message,
            type: type,
            timestamp: new Date().toISOString()
        });
        
        // 최대 100개 메시지만 저장
        if (messages.length > 100) {
            messages = messages.slice(-100);
        }
        
        localStorage.setItem(storageKey, JSON.stringify(messages));
    }

    // ==================== 이벤트 핸들러 ====================

    /**
     * 세션 목록 수신 처리
     */
    handleSessionsReceived(sessions) {
        console.log('세션 목록 수신:', sessions);
        const dynamoSessions = sessions || [];
        dynamoSessions.sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at));
        this.displaySessions(dynamoSessions);
    }

    /**
     * 메시지 목록 수신 처리
     */
    handleMessagesReceived(messages) {
        console.log('메시지 목록 수신:', messages);
        const dynamoMessages = messages || [];
        if (dynamoMessages.length > 0) {
            this.messagesEl.innerHTML = '';
            this.displayMessages(dynamoMessages);
            setTimeout(() => {
                this.addMessage('시스템', `DynamoDB에서 ${dynamoMessages.length}개 메시지를 불러왔습니다.`, 'system', false);
            }, 500);
        }
    }

    /**
     * 오류 처리
     */
    handleError(message) {
        this.hideTypingIndicator();
        this.addMessage('System', message, 'system');
    }

    /**
     * 이전 버전 메시지 처리
     */
    handleLegacyMessage(message) {
        if (message.startsWith('AI Assistant:')) {
            const content = message.replace('AI Assistant: ', '');
            this.addMarkdownMessage('AI', content, 'ai', true);
        }
    }

    /**
     * 세션 목록 요청
     */
    requestSessions() {
        setTimeout(() => {
            if (this.socket && this.socket.readyState === WebSocket.OPEN) {
                const message = JSON.stringify({ 
                    action: 'sendmessage', 
                    msg: '', 
                    internal_action: 'getsessions' 
                });
                console.log('세션 목록 요청:', message);
                this.socket.send(message);
            }
        }, 500);
    }

    // ==================== 유틸리티 ====================

    /**
     * 상태 업데이트
     */
    updateStatus(status, className) {
        this.statusEl.textContent = status;
        this.statusEl.className = `status ${className}`;
    }
}

// 애플리케이션 초기화
document.addEventListener('DOMContentLoaded', () => {
    new ChatApp();
});
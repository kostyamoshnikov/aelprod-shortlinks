(()=>{if('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/mobile-sw.js',{scope:'/',updateViaCache:'none'}).catch(()=>{});})();
